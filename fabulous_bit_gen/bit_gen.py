"""Pipeline from a FASM file and a spec pickle to .csv, .vh, .vhd and .bin."""

import pickle
from pathlib import Path
from typing import TYPE_CHECKING

from fasm_toolkit import parse_file
from loguru import logger

from fabulous_bit_gen.bitstream_format import resolve_bitstream_format
from fabulous_bit_gen.fasm_features import apply_fasm_features
from fabulous_bit_gen.frames import (
    build_binary_bitstream,
    build_csv_and_frame_data,
    compute_grid_size,
)
from fabulous_bit_gen.hdl import build_hdl_strings

if TYPE_CHECKING:
    from fabulous_bit_gen.spec import BitstreamSpec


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

    # initialized zero-filled bit arrays for masked and unmasked bitstreams
    total_bits = (
        bitstream_format.max_frames_per_col * bitstream_format.frame_bits_per_row
    )
    tile_bits = {tile: [0] * total_bits for tile in spec_dict["TileMap"]}
    tile_bits_no_mask = {tile: [0] * total_bits for tile in spec_dict["TileMap"]}

    carry_mux_remaps, touched_bits = apply_fasm_features(
        canonical_fasm, spec_dict, tile_bits, tile_bits_no_mask, bitstream_format
    )

    num_columns, num_rows = compute_grid_size(tile_bits)
    max_addressable_columns = 2**bitstream_format.frame_select_width
    if num_columns > max_addressable_columns:
        raise ValueError(
            f"Grid has {num_columns} columns but FRAME_SELECT_WIDTH "
            f"({bitstream_format.frame_select_width}) can only address "
            f"{max_addressable_columns}: column index would overflow "
            "the frame-select word"
        )
    verilog_str, vhdl_str = build_hdl_strings(
        tile_bits_no_mask,
        spec_dict,
        bitstream_format,
    )
    csv_str, bit_array, active_frames = build_csv_and_frame_data(
        tile_bits,
        spec_dict,
        num_rows,
        num_columns,
        bitstream_format,
        touched_bits=touched_bits,
    )
    bitstream_bytes = build_binary_bitstream(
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
