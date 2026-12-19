"""Wire-format settings, resolved once from the spec with module defaults."""

from dataclasses import dataclass
from enum import StrEnum

from loguru import logger

from fabulous_bit_gen.spec import ArchSpecKey, ArchSpecs, SpecFormatKeys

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


@dataclass(frozen=True)
class BitstreamFormat:
    """Typed bitstream wire-format settings resolved from spec/defaults."""

    frame_bits_per_row: int
    max_frames_per_col: int
    sync_header_hex: str
    frame_select_width: int
    desync_bit: int
    include_border_rows: bool = False
    fabulous_version: str = "1.0"
    multi_clk_domains: bool = False
    coordinate_origin: CoordinateOrigin = CoordinateOrigin.TOP_LEFT


def resolve_bitstream_format(spec_dict: SpecFormatKeys) -> BitstreamFormat:
    """Resolve bitstream-format settings from spec dict once with fallbacks."""

    def pick(key: ArchSpecKey, default: int | str | bool) -> int | str | bool:
        """Return key from ArchSpecs, then spec_dict top level, then default."""
        arch_specs = spec_dict.get("ArchSpecs", ArchSpecs())
        if key in arch_specs:
            return arch_specs[key]
        if key in spec_dict:
            return spec_dict[key]
        logger.debug(f"{key} missing in bitstream spec; using default {default!r}.")
        return default

    fmt = BitstreamFormat(
        frame_bits_per_row=int(pick("FrameBitsPerRow", FRAME_BITS_PER_ROW)),
        max_frames_per_col=int(pick("MaxFramesPerCol", MAX_FRAMES_PER_COL)),
        sync_header_hex=str(pick("SyncHeaderHex", SYNC_HEADER_HEX)),
        frame_select_width=int(pick("FrameSelectWidth", FRAME_SELECT_WIDTH)),
        desync_bit=int(pick("DesyncBit", DESYNC_BIT)),
        include_border_rows=bool(pick("IncludeBorderRows", False)),
        fabulous_version=str(pick("FABulousVersion", FABULOUS_VERSION)),
        multi_clk_domains=bool(pick("MultiClkDomains", False)),
        coordinate_origin=CoordinateOrigin(
            str(pick("CoordinateOrigin", CoordinateOrigin.TOP_LEFT))
        ),
    )

    if fmt.frame_select_width + 1 > fmt.frame_bits_per_row:
        raise ValueError(
            f"FRAME_SELECT_WIDTH ({fmt.frame_select_width}) (+ 1 DESYNC_BIT) "
            f"must be less than FRAME_BITS_PER_ROW ({fmt.frame_bits_per_row})"
        )

    selectable_frame_bits = fmt.frame_bits_per_row - fmt.frame_select_width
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
