"""Wire-format settings, resolved once from the spec with module defaults."""

import math
from dataclasses import dataclass
from enum import StrEnum

from loguru import logger

from fabulous_bit_gen.spec import ArchSpecs, SpecFormatKeys

FRAME_BITS_PER_ROW: int = 32
"""Default width of the both frame-select and frame-data words."""


FRAME_SELECT_WIDTH: int = 5
"""Width of the column-index field in the frame-select word."""


MAX_FRAMES_PER_COL: int = 20
"""Default number of one-hot frame strobe bits used per column."""


SYNC_HEADER_HEX: str = "00AAFF01000000010000000000000000FAB0FAB1"
"""Default FABulous sync header that opens every bitstream."""


DESYNC_BIT: int = 20
"""Bit position of the desync flag inside the frame-select word.

Must be >= MaxFramesPerCol (outside frame strobe range)
and < FRAME_BITS_PER_ROW - FRAME_SELECT_WIDTH (outside column-index field).
"""


FABULOUS_VERSION: str = "1.0"
"""Default FABulous version string."""


class CoordinateOrigin(StrEnum):
    """Grid corner that holds tile coordinate X0Y0 in the spec and FASM."""

    TOP_LEFT = "top_left"
    BOTTOM_LEFT = "bottom_left"


DEFAULT_ARCH_SPECS: ArchSpecs = {
    "FrameBitsPerRow": FRAME_BITS_PER_ROW,
    "MaxFramesPerCol": MAX_FRAMES_PER_COL,
    "SyncHeaderHex": SYNC_HEADER_HEX,
    "FrameSelectWidth": FRAME_SELECT_WIDTH,
    "DesyncBit": DESYNC_BIT,
    "IncludeBorderRows": False,
    "FABulousVersion": FABULOUS_VERSION,
    "MultiClkDomains": False,
    "CoordinateOrigin": CoordinateOrigin.TOP_LEFT,
}
"""Wire-format value used for each key that the spec leaves out."""


@dataclass(frozen=True)
class BitstreamFormat:
    """Resolved wire format; the only definition of the frame-select word.

    The word is big-endian and ``frame_bits_per_row`` wide. The column index fills
    the top ``frame_select_width`` bits and the one-hot frame strobe the bottom
    ``max_frames_per_col`` bits. ``desync_bit`` lies between the two fields.
    """

    frame_bits_per_row: int
    max_frames_per_col: int
    sync_header_hex: str
    frame_select_width: int
    desync_bit: int
    include_border_rows: bool
    fabulous_version: str
    multi_clk_domains: bool
    coordinate_origin: CoordinateOrigin

    @property
    def bits_per_tile(self) -> int:
        """Configuration bits that one tile holds across all frames."""
        return self.max_frames_per_col * self.frame_bits_per_row

    @property
    def column_shift(self) -> int:
        """Lowest bit of the column index in the frame-select word."""
        return self.frame_bits_per_row - self.frame_select_width

    @property
    def max_columns(self) -> int:
        """Number of columns that the column index can address."""
        return 1 << self.frame_select_width

    def frame_select_word(self, *, column: int, frame: int) -> bytes:
        """Return the word that addresses one frame of one column."""
        return self._pack_word(column << self.column_shift | 1 << frame)

    def desync_word(self) -> bytes:
        """Return the word that ends the bitstream."""
        return self._pack_word(1 << self.desync_bit)

    def _pack_word(self, value: int) -> bytes:
        return value.to_bytes(math.ceil(self.frame_bits_per_row / 8), byteorder="big")


def resolve_bitstream_format(spec_dict: SpecFormatKeys) -> BitstreamFormat:
    """Resolve the wire format, or raise ValueError if it is unknown or invalid."""
    spec_arch_specs = spec_dict.get("ArchSpecs", ArchSpecs())
    unknown_keys = sorted(spec_arch_specs.keys() - DEFAULT_ARCH_SPECS.keys())
    if unknown_keys:
        raise ValueError(
            f"This FABulous-bit-gen version does not implement ArchSpecs keys "
            f"{unknown_keys}. Upgrade FABulous-bit-gen to match the bitstream spec."
        )

    supplied: SpecFormatKeys = {**spec_dict, **spec_arch_specs}
    for key, default in DEFAULT_ARCH_SPECS.items():
        if key not in supplied:
            logger.debug(f"{key} missing in bitstream spec; using default {default!r}.")
    arch_specs: SpecFormatKeys = {**DEFAULT_ARCH_SPECS, **supplied}

    fmt = BitstreamFormat(
        frame_bits_per_row=int(arch_specs["FrameBitsPerRow"]),
        max_frames_per_col=int(arch_specs["MaxFramesPerCol"]),
        sync_header_hex=str(arch_specs["SyncHeaderHex"]),
        frame_select_width=int(arch_specs["FrameSelectWidth"]),
        desync_bit=int(arch_specs["DesyncBit"]),
        include_border_rows=bool(arch_specs["IncludeBorderRows"]),
        fabulous_version=str(arch_specs["FABulousVersion"]),
        multi_clk_domains=bool(arch_specs["MultiClkDomains"]),
        coordinate_origin=CoordinateOrigin(str(arch_specs["CoordinateOrigin"])),
    )

    if fmt.frame_select_width + 1 > fmt.frame_bits_per_row:
        raise ValueError(
            f"FRAME_SELECT_WIDTH ({fmt.frame_select_width}) (+ 1 DESYNC_BIT) "
            f"must be less than FRAME_BITS_PER_ROW ({fmt.frame_bits_per_row})"
        )

    selectable_frame_bits = fmt.column_shift
    if fmt.max_frames_per_col > selectable_frame_bits:
        raise ValueError(
            f"MaxFramesPerCol ({fmt.max_frames_per_col}) exceeds "
            "FRAME_BITS_PER_ROW minus FRAME_SELECT_WIDTH "
            f"({selectable_frame_bits}): frame index would overlap the "
            "column index bits"
        )
    if fmt.desync_bit < fmt.max_frames_per_col:
        raise ValueError(
            f"DESYNC_BIT ({fmt.desync_bit}) must be >= MaxFramesPerCol "
            f"({fmt.max_frames_per_col}) so it does not overlap frame strobe bits"
        )
    if fmt.desync_bit >= selectable_frame_bits:
        raise ValueError(
            f"DESYNC_BIT ({fmt.desync_bit}) must be less than "
            f"{selectable_frame_bits} so it does not overlap "
            "the column select bits in the frame-select word"
        )
    return fmt
