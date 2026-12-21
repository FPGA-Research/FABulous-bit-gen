"""Decoders for the gen_bitstream output files, independent of the package code."""


def csv_frames(csv: str) -> dict[tuple[str, int], str]:
    """Map each tile and frame index in the CSV to its frame bit string."""
    frames: dict[tuple[str, int], str] = {}
    tile_key = ""
    for fields in (line.split(",") for line in csv.splitlines() if line):
        if fields[0].startswith("frame"):
            frames[(tile_key, int(fields[1]))] = fields[3]
        else:
            tile_key = fields[0]
    return frames


def csv_set_bits(csv: str) -> dict[str, set[int]]:
    """Map each tile in the CSV to the indices of its configuration bits set to 1."""
    set_bits: dict[str, set[int]] = {}
    for (tile_key, frame), word in csv_frames(csv).items():
        set_bits.setdefault(tile_key, set()).update(
            frame * len(word) + index
            for index, bit in enumerate(reversed(word))
            if bit == "1"
        )
    return set_bits


def _hdl_tile_name(identifier: str) -> str:
    return identifier.removeprefix("Tile_").removesuffix("_Emulate_Bitstream")


def verilog_vectors(verilog: str) -> dict[str, str]:
    """Map each tile in the Verilog header to its bit vector, MSB first."""
    return {
        _hdl_tile_name(name): value.split("'b")[1]
        for _, name, value in (
            line.split() for line in verilog.splitlines() if line.startswith("`define")
        )
    }


def vhdl_vectors(vhdl: str) -> dict[str, str]:
    """Map each tile in the VHDL package to its bit vector, MSB first."""
    return {
        _hdl_tile_name(line.split()[1]): line.split('"')[1]
        for line in vhdl.splitlines()
        if line.startswith("constant")
    }


def tile_vector(*set_bits: int) -> str:
    """Return the default 640-bit HDL vector with the given bit indices set."""
    return format(sum(1 << bit for bit in set_bits), "0640b")


def blank_bitstream(*, columns: int, rows: int) -> bytes:
    """Return the default-format .bin of a fabric with no configuration bit set.

    ``rows`` counts the emitted rows, so border rows are not part of it.
    """
    bitstream = bytes.fromhex("00AAFF01000000010000000000000000FAB0FAB1")
    for column in range(columns):
        for frame in range(20):
            bitstream += (column << 27 | 1 << frame).to_bytes(4, byteorder="big")
            bitstream += bytes(4 * rows)
    return bitstream + (1 << 20).to_bytes(4, byteorder="big")
