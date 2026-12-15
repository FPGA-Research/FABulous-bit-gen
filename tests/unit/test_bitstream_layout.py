"""Tests of gen_bitstream outputs against the wire format in the bit_gen docstring."""

import copy
import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fabulous_bit_gen.bit_gen import gen_bitstream
from fabulous_bit_gen.custom_exception import SpecMissMatch

TILE_MAP: dict[str, str] = {
    "X0Y0": "S_TERM",
    "X1Y0": "NULL",
    "X0Y1": "W_IO",
    "X1Y1": "LUT4AB",
    "X0Y2": "N_TERM",
    "X1Y2": "NULL",
}
NUM_COLUMNS = 2


@dataclass(frozen=True)
class Geometry:
    frame_bits_per_row: int
    max_frames_per_col: int
    frame_select_width: int
    desync_bit: int
    sync_header_hex: str

    @property
    def word_bytes(self) -> int:
        return self.frame_bits_per_row // 8

    @property
    def tile_bits(self) -> int:
        return self.frame_bits_per_row * self.max_frames_per_col


@dataclass(frozen=True)
class BorderMode:
    include_border_rows: bool
    emitted_rows: tuple[int, ...]
    hdl_tiles: tuple[str, ...]


@dataclass(frozen=True)
class Outputs:
    binary: bytes
    csv: str
    verilog: str
    vhdl: str


DEFAULT_GEOMETRY = Geometry(
    frame_bits_per_row=32,
    max_frames_per_col=20,
    frame_select_width=5,
    desync_bit=20,
    sync_header_hex="00AAFF01000000010000000000000000FAB0FAB1",
)
NARROW_GEOMETRY = Geometry(
    frame_bits_per_row=16,
    max_frames_per_col=4,
    frame_select_width=4,
    desync_bit=7,
    sync_header_hex="A1B2C3D4",
)
INTERIOR_ONLY = BorderMode(
    include_border_rows=False,
    emitted_rows=(1,),
    hdl_tiles=("X0Y1", "X1Y1"),
)
WITH_BORDER = BorderMode(
    include_border_rows=True,
    emitted_rows=(2, 1, 0),
    hdl_tiles=("X0Y0", "X0Y1", "X1Y1", "X0Y2"),
)


def feature_bits(geometry: Geometry) -> dict[tuple[int, int], dict[str, list[int]]]:
    return {
        (0, 1): {"IO.EN": [1]},
        (1, 1): {"LUT4.INIT": [0, geometry.frame_bits_per_row + 3]},
        (0, 2): {"TERM.EN": [geometry.frame_bits_per_row - 1]},
    }


def build_spec(*, geometry: Geometry, include_border_rows: bool) -> dict[str, Any]:
    tile_specs: dict[str, dict[str, dict[int, str]]] = {
        tile_key: {} for tile_key, tile_type in TILE_MAP.items() if tile_type != "NULL"
    }
    for (x, y), features in feature_bits(geometry).items():
        tile_specs[f"X{x}Y{y}"] = {
            name: dict.fromkeys(bits, "1") for name, bits in features.items()
        }
    full_frame = {0: "1" * geometry.frame_bits_per_row}
    return {
        "ArchSpecs": {
            "FrameBitsPerRow": geometry.frame_bits_per_row,
            "MaxFramesPerCol": geometry.max_frames_per_col,
            "FrameSelectWidth": geometry.frame_select_width,
            "DesyncBit": geometry.desync_bit,
            "SyncHeaderHex": geometry.sync_header_hex,
            "IncludeBorderRows": include_border_rows,
        },
        "TileMap": dict(TILE_MAP),
        "TileSpecs": tile_specs,
        "TileSpecs_No_Mask": copy.deepcopy(tile_specs),
        "FrameMap": {
            "NULL": {},
            "S_TERM": {},
            "N_TERM": {},
            "W_IO": full_frame,
            "LUT4AB": full_frame,
        },
        "FrameMapEncode": {},
    }


def fasm_text(geometry: Geometry) -> str:
    return "".join(
        f"X{x}Y{y}.{name}\n"
        for (x, y), features in feature_bits(geometry).items()
        for name in features
    )


def run_gen_bitstream(*, output_dir: Path, spec: dict[str, Any], fasm: str) -> Outputs:
    spec_file = output_dir / "spec.bin"
    fasm_file = output_dir / "top.fasm"
    output_base = output_dir / "top.bin"
    spec_file.write_bytes(pickle.dumps(spec))
    fasm_file.write_text(fasm)
    gen_bitstream(str(fasm_file), str(spec_file), str(output_base))
    return Outputs(
        binary=output_base.read_bytes(),
        csv=output_base.with_suffix(".csv").read_text(),
        verilog=output_base.with_suffix(".vh").read_text(),
        vhdl=output_base.with_suffix(".vhd").read_text(),
    )


def expected_row_words(geometry: Geometry) -> dict[tuple[int, int, int], int]:
    words: dict[tuple[int, int, int], int] = {}
    for (x, y), features in feature_bits(geometry).items():
        for bits in features.values():
            for bit in bits:
                key = (x, y, bit // geometry.frame_bits_per_row)
                words[key] = words.get(key, 0) | 1 << (
                    bit % geometry.frame_bits_per_row
                )
    return words


def expected_tile_vectors(geometry: Geometry) -> dict[str, str]:
    vectors = dict.fromkeys(
        (key for key, tile_type in TILE_MAP.items() if tile_type != "NULL"), 0
    )
    for (x, y), features in feature_bits(geometry).items():
        vectors[f"X{x}Y{y}"] = sum(
            1 << bit for bits in features.values() for bit in bits
        )
    return {
        key: format(value, f"0{geometry.tile_bits}b") for key, value in vectors.items()
    }


def csv_frames(csv: str) -> dict[tuple[str, int], str]:
    frames: dict[tuple[str, int], str] = {}
    tile_key = ""
    for fields in (line.split(",") for line in csv.splitlines() if line):
        if fields[0].startswith("frame"):
            frames[(tile_key, int(fields[1]))] = fields[3]
        else:
            tile_key = fields[0]
    return frames


def hdl_tile_name(identifier: str) -> str:
    return identifier.removeprefix("Tile_").removesuffix("_Emulate_Bitstream")


def verilog_vectors(verilog: str) -> dict[str, str]:
    return {
        hdl_tile_name(name): value.split("'b")[1]
        for _, name, value in (
            line.split() for line in verilog.splitlines() if line.startswith("`define")
        )
    }


def vhdl_vectors(vhdl: str) -> dict[str, str]:
    return {
        hdl_tile_name(line.split()[1]): line.split('"')[1]
        for line in vhdl.splitlines()
        if line.startswith("constant")
    }


@pytest.fixture(params=[DEFAULT_GEOMETRY, NARROW_GEOMETRY], ids=["default", "narrow"])
def geometry(request: pytest.FixtureRequest) -> Geometry:
    return request.param


@pytest.fixture(params=[INTERIOR_ONLY, WITH_BORDER], ids=["interior", "border"])
def border_mode(request: pytest.FixtureRequest) -> BorderMode:
    return request.param


@pytest.fixture
def outputs(
    temp_output_dir: Path, geometry: Geometry, border_mode: BorderMode
) -> Outputs:
    return run_gen_bitstream(
        output_dir=temp_output_dir,
        spec=build_spec(
            geometry=geometry, include_border_rows=border_mode.include_border_rows
        ),
        fasm=fasm_text(geometry),
    )


def test_binary_matches_documented_wire_format(
    outputs: Outputs, geometry: Geometry, border_mode: BorderMode
) -> None:
    """Binary is header, select word plus row words per column frame, then desync."""
    words = expected_row_words(geometry)

    def word(value: int) -> bytes:
        return value.to_bytes(geometry.word_bytes, byteorder="big")

    column_shift = geometry.frame_bits_per_row - geometry.frame_select_width
    expected = bytes.fromhex(geometry.sync_header_hex)
    for x in range(NUM_COLUMNS):
        for frame in range(geometry.max_frames_per_col):
            expected += word(x << column_shift | 1 << frame)
            expected += b"".join(
                word(words.get((x, y, frame), 0)) for y in border_mode.emitted_rows
            )
    expected += word(1 << geometry.desync_bit)

    assert outputs.binary == expected


def test_csv_lists_emitted_rows_top_down(
    outputs: Outputs, geometry: Geometry, border_mode: BorderMode
) -> None:
    """CSV holds every emitted tile, Y descending then X ascending, LSB last."""
    words = expected_row_words(geometry)
    expected = {
        (f"X{x}Y{y}", frame): format(
            words.get((x, y, frame), 0), f"0{geometry.frame_bits_per_row}b"
        )
        for y in border_mode.emitted_rows
        for x in range(NUM_COLUMNS)
        for frame in range(geometry.max_frames_per_col)
    }

    assert list(csv_frames(outputs.csv).items()) == list(expected.items())


def test_hdl_emits_non_null_tiles_msb_first(
    outputs: Outputs, geometry: Geometry, border_mode: BorderMode
) -> None:
    """Verilog and VHDL hold one MSB-first vector per tile with frames or borders."""
    vectors = expected_tile_vectors(geometry)
    expected = {key: vectors[key] for key in border_mode.hdl_tiles}

    assert verilog_vectors(outputs.verilog) == expected
    assert vhdl_vectors(outputs.vhdl) == expected


@pytest.mark.parametrize("section", ["TileMap", "TileSpecs", "TileSpecs_No_Mask"])
def test_fasm_tile_absent_from_spec_section_raises(
    temp_output_dir: Path, section: str
) -> None:
    """A FASM tile missing from any spec section raises SpecMissMatch."""
    spec = build_spec(geometry=DEFAULT_GEOMETRY, include_border_rows=False)
    del spec[section]["X1Y1"]

    with pytest.raises(SpecMissMatch):
        run_gen_bitstream(
            output_dir=temp_output_dir, spec=spec, fasm=fasm_text(DEFAULT_GEOMETRY)
        )
