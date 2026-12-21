"""Pipeline from a FASM file and a spec pickle to .csv, .vh, .vhd and .bin.

Binary bitstream structure::

    [ 20-byte sync header           ]
    for each column (x = 0 ... num_columns-1):
      for each frame (f = 0 ... MaxFramesPerCol-1):
        [ frame-select word         ]  - addresses column + frame
        [ frame data bytes          ]  - num_rows x ceil(FrameBitsPerRow/8) bytes
    [ desync frame                  ]  - bit DESYNC_BIT set

Frame-select word (FrameBitsPerRow-bit, big-endian) - default layout:
  - Bits [31:27]: column index (FrameSelectWidth = 5 bits, normal binary order).
  - Bits [26:21]: unused in the default configuration (always 0).
  - Bit  [20]:    desync flag (desync_flag) - set only in the trailing desync frame.
  - Bits [19:0]:  frame strobe - bit ``f`` set selects frame index ``f``
                  (one-hot, supports up to 20 frames, indices 0-19).

Frame data bytes:
  Concatenation of FrameBitsPerRow configuration bits from each emitted row
  of that column, south row first, bit-reversed per row, packed into bytes.
  South row first is Y descending under ``CoordinateOrigin`` ``top_left``
  (the default) and Y ascending under ``bottom_left``.
  Emitted rows are interior-only by default, or all rows when
  ``include_border_rows`` is enabled.
"""

import math
import pickle
import re
from pathlib import Path

from fasm_toolkit import parse_file
from loguru import logger

from fabulous_bit_gen.bitstream_format import (
    BitstreamFormat,
    CoordinateOrigin,
    resolve_bitstream_format,
)
from fabulous_bit_gen.custom_exception import SpecMissMatch
from fabulous_bit_gen.fasm_features import apply_fasm_features
from fabulous_bit_gen.hdl import build_hdl_strings
from fabulous_bit_gen.spec import BitstreamSpec


def bitstring_to_bytes(s: str) -> bytes:
    """Convert a binary string to big-endian bytes.

    Parameters
    ----------
    s : str
        Binary string, e.g. ``'10110101'``.

    Returns
    -------
    bytes
        Big-endian representation, padded to ``ceil(len(s) / 8)`` bytes.
    """
    return int(s, 2).to_bytes(math.ceil(len(s) / 8), byteorder="big")


def _compute_grid_size(tile_bits: dict[str, list[int]]) -> tuple[int, int]:
    """Compute grid dimensions from XnYm tile keys (one-based counts).

    Parameters
    ----------
    tile_bits : dict[str, list[int]]
        Per-tile bit arrays keyed by tile location strings (e.g. ``'X0Y1'``).

    Returns
    -------
    tuple[int, int]
        ``(num_columns, num_rows)``.

    Raises
    ------
    ValueError
        If any tile key does not match the ``XnYm`` format.
    """
    num_columns = 0
    num_rows = 0
    tile_coord_re: re.Pattern[str] = re.compile(r"X(\d+)Y(\d+)")

    for tile_key in tile_bits:
        coords_match = tile_coord_re.fullmatch(tile_key)
        if coords_match is None:
            raise ValueError(f"Tile key '{tile_key}' does not match XnYm format")
        num_columns = max(int(coords_match.group(1)) + 1, num_columns)
        num_rows = max(int(coords_match.group(2)) + 1, num_rows)
    return num_columns, num_rows


def _build_csv_and_frame_data(
    tile_bits: dict[str, list[int]],
    spec_dict: BitstreamSpec,
    num_rows: int,
    num_columns: int,
    bitstream_format: BitstreamFormat,
    touched_bits: dict[str, set[int]] | None = None,
) -> tuple[str, list[list[bytes]], set[tuple[int, int]]]:
    """Build the CSV output string, frame byte arrays, and active frame set.

    Frame data concatenates one row at a time, south row first, with the bits of
    each row reversed. South first is Y descending for ``CoordinateOrigin.TOP_LEFT``
    and ascending for ``BOTTOM_LEFT``. The top and bottom border rows are left out
    unless ``include_border_rows`` is set.

    Parameters
    ----------
    tile_bits : dict[str, list[int]]
        Masked per-tile bit arrays.
    spec_dict : BitstreamSpec
        Must contain ``TileMap``.
    num_rows : int
        Total row count from ``_compute_grid_size``.
    num_columns : int
        Total column count from ``_compute_grid_size``.
    bitstream_format : BitstreamFormat
        Supplies frame dimensions and ``include_border_rows``.
    touched_bits : dict[str, set[int]] | None
        Optional per-tile sets of masked bit indices written by FASM features.
        Used to compute which ``(col, frame_idx)`` pairs received functional
        configuration bits on emitted rows.

    Returns
    -------
    tuple[str, list[list[bytes]], set[tuple[int, int]]]
        ``(csv_str, bit_array, active_frames)`` where ``bit_array[col][frame]``
        holds the packed bytes for binary assembly and ``active_frames`` holds
        all ``(col, frame_idx)`` pairs touched by FASM features on emitted rows.

    Raises
    ------
    SpecMissMatch
        If a non-NULL tile key is missing from the initialized tile bits.
    """
    csv_str = ""
    bit_array = [
        [b"" for _ in range(bitstream_format.max_frames_per_col)]
        for _ in range(num_columns)
    ]
    active_frames: set[tuple[int, int]] = set()

    if bitstream_format.include_border_rows:
        logger.info("Border rows included in bitstream.")
        ascending_y = range(num_rows)
    else:
        logger.info("Border rows excluded from bitstream (default).")
        ascending_y = range(1, num_rows - 1)

    if bitstream_format.coordinate_origin is CoordinateOrigin.BOTTOM_LEFT:
        south_to_north = ascending_y
    else:
        south_to_north = ascending_y[::-1]

    for y in south_to_north:
        for x in range(num_columns):
            tile_key = f"X{x}Y{y}"
            tile_type = spec_dict["TileMap"].get(tile_key, "NULL")

            tile_csv = f"{tile_key},{tile_type},{x},{y}\n"

            if tile_type != "NULL" and touched_bits is not None:
                for bit_idx in touched_bits.get(tile_key, ()):
                    frame_idx = bit_idx // bitstream_format.frame_bits_per_row
                    active_frames.add((x, frame_idx))

            for frame_idx in range(bitstream_format.max_frames_per_col):
                if tile_type == "NULL":
                    frame_bits = "0" * bitstream_format.frame_bits_per_row
                else:
                    if tile_key not in tile_bits:
                        raise SpecMissMatch(
                            "Tile location "
                            f"'{tile_key}' missing from initialized tile bits"
                        )
                    # Slice this frame's bits from the flat per-tile array and
                    # bit-reverse: the spec stores bits in frame-ascending order
                    # but we need them reversed within each row.
                    offset = bitstream_format.frame_bits_per_row * frame_idx
                    raw = tile_bits[tile_key][
                        offset : offset + bitstream_format.frame_bits_per_row
                    ]
                    frame_bits = "".join(map(str, raw))[::-1]

                tile_csv += (
                    f"frame{frame_idx},{frame_idx},"
                    f"{bitstream_format.frame_bits_per_row},{frame_bits}\n"
                )

                bit_array[x][frame_idx] += bitstring_to_bytes(frame_bits)

            csv_str += tile_csv + "\n"

    return csv_str, bit_array, active_frames


def _build_binary_bitstream(
    bit_array: list[list[bytes]],
    num_columns: int,
    bitstream_format: BitstreamFormat,
    active_frames: set[tuple[int, int]] | None = None,
    sparse: bool = False,
) -> bytes:
    """Assemble binary bitstream: sync header + frame-select/data pairs + desync frame.

    Parameters
    ----------
    bit_array : list[list[bytes]]
        Packed frame bytes indexed as ``bit_array[col][frame]``.
    num_columns : int
        Total number of columns in the grid.
    bitstream_format : BitstreamFormat
        Wire-format settings.
    active_frames : set[tuple[int, int]] | None
        Set of ``(col, frame_idx)`` pairs touched by FASM features. Required
        when ``sparse`` is ``True``.
    sparse : bool
        When ``True``, omit untouched frames (frames not in ``active_frames``)
        from the binary output while preserving all touched frames even if their
        functional bit values are zero. Defaults to ``False``.

    Returns
    -------
    bytes
        Complete binary bitstream.

    Raises
    ------
    ValueError
        If ``sparse`` is ``True`` and ``active_frames`` is ``None``.
    """
    if sparse and active_frames is None:
        raise ValueError("active_frames must be provided when sparse=True")

    # Add sync header at the start
    bitstream = bytes.fromhex(bitstream_format.sync_header_hex)

    total_frames = 0
    written_frames = 0
    for col in range(num_columns):
        for frame_idx, frame_data in enumerate(bit_array[col]):
            total_frames += 1
            if (
                sparse
                and active_frames is not None
                and (col, frame_idx) not in active_frames
            ):
                continue
            written_frames += 1
            bitstream += bitstream_format.frame_select_word(column=col, frame=frame_idx)
            bitstream += frame_data

    if sparse:
        omitted_frames = total_frames - written_frames
        logger.info(
            f"Sparse bitstream: wrote {written_frames}/{total_frames} touched "
            f"frames (omitted {omitted_frames})."
        )
        if active_frames:
            frames_by_col: dict[int, list[int]] = {}
            for col, frame_idx in sorted(active_frames):
                frames_by_col.setdefault(col, []).append(frame_idx)
            for col, frames in frames_by_col.items():
                logger.debug(f"  Column {col} active frames: {frames}")

    return bitstream + bitstream_format.desync_word()


def gen_bitstream(
    fasm_file: str | Path,
    spec_file: str | Path,
    bitstream_file: str | Path,
    sparse: bool = False,
) -> None:
    """Generate bitstream outputs (.csv, .vh, .vhd, .bin) from a FASM file and spec.

    Parameters
    ----------
    fasm_file : str | Path
        Path to the FASM file.
    spec_file : str | Path
        Path to the pickle spec file
        (``TileMap``, ``TileSpecs``, ``FrameMap``, ``ArchSpecs``, ...).
    bitstream_file : str | Path
        Base output path; extension is replaced for each output format.
    sparse : bool
        When ``True``, generate a sparse binary ``.bin`` bitstream that omits
        frames untouched by any FASM feature (frames with zero-valued functional
        bits are preserved). ``.csv``, ``.vh``, and ``.vhd`` outputs are
        unchanged. Only safe when untouched fabric latches do not need to be
        cleared. Defaults to ``False``.

    Raises
    ------
    ValueError
        If the bitstream format is invalid or the grid exceeds
        ``FRAME_SELECT_WIDTH`` capacity.
    """
    fasm_path, spec_path, output_base = (
        Path(fasm_file),
        Path(spec_file),
        Path(bitstream_file),
    )
    canonical_fasm = parse_file(fasm_path).canonical()
    if not canonical_fasm:
        logger.warning(
            "FASM file contains no features; the generated bitstream will be all zeros."
        )

    with spec_path.open("rb") as f:
        spec_dict: BitstreamSpec = pickle.load(f)

    bitstream_format = resolve_bitstream_format(spec_dict)

    total_bits = bitstream_format.bits_per_tile
    tile_bits = {tile: [0] * total_bits for tile in spec_dict["TileMap"]}
    tile_bits_no_mask = {tile: [0] * total_bits for tile in spec_dict["TileMap"]}

    carry_mux_remaps, touched_bits = apply_fasm_features(
        canonical_fasm, spec_dict, tile_bits, tile_bits_no_mask, bitstream_format
    )

    num_columns, num_rows = _compute_grid_size(tile_bits)
    if num_columns > bitstream_format.max_columns:
        raise ValueError(
            f"Grid has {num_columns} columns but FRAME_SELECT_WIDTH "
            f"({bitstream_format.frame_select_width}) can only address "
            f"{bitstream_format.max_columns}: column index would overflow "
            "the frame-select word"
        )
    verilog_str, vhdl_str = build_hdl_strings(
        tile_bits_no_mask,
        spec_dict,
        bitstream_format,
    )
    csv_str, bit_array, active_frames = _build_csv_and_frame_data(
        tile_bits,
        spec_dict,
        num_rows,
        num_columns,
        bitstream_format,
        touched_bits=touched_bits,
    )
    bitstream_bytes = _build_binary_bitstream(
        bit_array,
        num_columns,
        bitstream_format,
        active_frames=active_frames,
        sparse=sparse,
    )

    output_base.with_suffix(".csv").write_text(csv_str)
    output_base.with_suffix(".vh").write_text(verilog_str)
    output_base.with_suffix(".vhd").write_text(vhdl_str)
    output_base.with_suffix(".bin").write_bytes(bitstream_bytes)

    if carry_mux_remaps:
        logger.warning(
            f"Remapped {carry_mux_remaps} carry mux feature(s) between I0mux and "
            "IOmux: the FASM and bitstream spec spell it differently. Your FABulous "
            "project or nextpnr might need an update."
        )


genBitstream = gen_bitstream
