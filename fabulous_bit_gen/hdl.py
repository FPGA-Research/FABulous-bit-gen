"""Verilog and VHDL emulation constants built from the unmasked tile bits."""

from string import Template

from fabulous_bit_gen.bitstream_format import BitstreamFormat
from fabulous_bit_gen.spec import BitstreamSpec

VERILOG_DEFINE = Template("""\
// $tile, $tile_type
`define Tile_${tile}_Emulate_Bitstream $size'b$bits
""")

VHDL_CONSTANT = Template("""\
--$tile, $tile_type
constant Tile_${tile}_Emulate_Bitstream : std_logic_vector($size-1 downto 0) := "$bits";
""")

VHDL_PACKAGE = Template("""\
library IEEE;
use IEEE.STD_LOGIC_1164.ALL;

package emulate_bitstream is
${constants}end package emulate_bitstream;""")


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
    verilog_defines: list[str] = []
    vhdl_constants: list[str] = []
    for tile_key, bits in tile_bits_no_mask.items():
        tile_type = spec_dict["TileMap"][tile_key]
        frame_map_entry = spec_dict["FrameMap"].get(tile_type, {})
        if tile_type == "NULL" or (
            len(frame_map_entry) == 0 and not bitstream_format.include_border_rows
        ):
            continue

        fields = {
            "tile": tile_key,
            "tile_type": tile_type,
            "size": bitstream_format.bits_per_tile,
            "bits": "".join(map(str, reversed(bits))),
        }
        verilog_defines.append(VERILOG_DEFINE.substitute(fields))
        vhdl_constants.append(VHDL_CONSTANT.substitute(fields))
    return (
        "".join(verilog_defines),
        VHDL_PACKAGE.substitute(constants="".join(vhdl_constants)),
    )
