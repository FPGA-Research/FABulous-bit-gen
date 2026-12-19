"""Verilog and VHDL emulation constants built from the unmasked tile bits."""

from fabulous_bit_gen.bitstream_format import BitstreamFormat
from fabulous_bit_gen.spec import BitstreamSpec


def build_hdl_strings(
    tile_bits_no_mask: dict[str, list[int]],
    spec_dict: BitstreamSpec,
    bitstream_format: BitstreamFormat,
) -> tuple[str, str]:
    """Build Verilog (.vh) and VHDL (.vhd) emulation bitstream constant strings.

    One define/constant per non-NULL tile; bit vector in descending index order
    (MSB first) as required by both HDL formats.

    Parameters
    ----------
    tile_bits_no_mask : dict[str, list[int]]
        Unmasked per-tile bit arrays.
    spec_dict : BitstreamSpec
        Must contain ``TileMap`` and ``FrameMap``.
    bitstream_format : BitstreamFormat
        Supplies frame dimensions and ``include_border_rows``.

    Returns
    -------
    tuple[str, str]
        ``(verilog_str, vhdl_str)``.
    """
    total_bits = (
        bitstream_format.max_frames_per_col * bitstream_format.frame_bits_per_row
    )

    verilog_str = ""
    vhdl_str = (
        "library IEEE;\nuse IEEE.STD_LOGIC_1164.ALL;\n\npackage emulate_bitstream is\n"
    )
    for tile_key, bits in tile_bits_no_mask.items():
        tile_type = spec_dict["TileMap"][tile_key]
        frame_map_entry = spec_dict["FrameMap"].get(tile_type, {})
        if tile_type == "NULL" or (
            len(frame_map_entry) == 0 and not bitstream_format.include_border_rows
        ):
            continue

        verilog_str += f"// {tile_key}, {tile_type}\n"
        verilog_str += f"`define Tile_{tile_key}_Emulate_Bitstream {total_bits}'b"

        vhdl_str += f"--{tile_key}, {tile_type}\n"
        vhdl_str += (
            f"constant Tile_{tile_key}_Emulate_Bitstream : std_logic_vector("
            f'{total_bits}-1 downto 0) := "'
        )

        bit_vec = "".join(map(str, reversed(bits)))
        verilog_str += bit_vec + "\n"
        vhdl_str += bit_vec + '";\n'
    vhdl_str += "end package emulate_bitstream;"
    return verilog_str, vhdl_str
