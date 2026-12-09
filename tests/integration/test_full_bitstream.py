"""Integration tests using real test data."""

import copy
import pickle
import re

import pytest

from fabulous_bit_gen.bit_gen import (
    CoordinateOrigin,
    _compute_grid_size,
    _resolve_bitstream_format,
    gen_bitstream,
)

_TILE_KEY = re.compile(r"^X(\d+)Y(\d+)")


def _mirror_tile_key(key: str, num_rows: int) -> str:
    match = _TILE_KEY.match(key)
    assert match is not None, key
    return f"X{match[1]}Y{num_rows - 1 - int(match[2])}{key[match.end() :]}"


class TestFullBitstreamIntegration:
    """Integration tests run against every test design."""

    def test_all_output_files_created(
        self,
        real_spec_dict,
        design,
        temp_output_dir,
    ) -> None:
        """All 4 output files should be created."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        assert output_base.with_suffix(".bin").exists()
        assert output_base.with_suffix(".csv").exists()
        assert output_base.with_suffix(".vh").exists()
        assert output_base.with_suffix(".vhd").exists()

    def test_bitstream_output_matches_expected(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """Bitstream output should match reference file byte-for-byte."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        assert (
            output_base.with_suffix(".bin").read_bytes()
            == design.reference.bin.read_bytes()
        )

    def test_csv_output_matches_expected(
        self,
        real_spec_dict,
        design,
        temp_output_dir,
    ) -> None:
        """CSV output should match reference file line-by-line."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        generated_lines = [
            line.strip()
            for line in output_base.with_suffix(".csv").read_text().strip().split("\n")
        ]
        expected_lines = [
            line.strip()
            for line in design.reference.csv.read_text().strip().split("\n")
        ]

        assert generated_lines == expected_lines

    def test_verilog_output_matches_expected(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """Verilog output should match reference file line-by-line."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        generated_lines = [
            line.strip()
            for line in output_base.with_suffix(".vh").read_text().strip().split("\n")
        ]
        expected_lines = [
            line.strip() for line in design.reference.vh.read_text().strip().split("\n")
        ]

        assert generated_lines == expected_lines

    def test_vhdl_output_matches_expected(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """VHDL output should match reference file line-by-line."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        generated_lines = [
            line.strip()
            for line in output_base.with_suffix(".vhd").read_text().strip().split("\n")
        ]
        expected_lines = [
            line.strip()
            for line in design.reference.vhd.read_text().strip().split("\n")
        ]

        assert generated_lines == expected_lines

    def test_bottom_left_spec_matches_top_left_reference_binary(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """A spec and FASM mirrored to bottom-left emit the reference binary."""
        num_rows = 1 + max(
            int(_TILE_KEY.match(key)[2]) for key in real_spec_dict["TileMap"]
        )
        spec = copy.deepcopy(real_spec_dict)
        for table in ("TileMap", "TileSpecs", "TileSpecs_No_Mask"):
            spec[table] = {
                _mirror_tile_key(key, num_rows): value
                for key, value in spec[table].items()
            }
        spec["ArchSpecs"]["CoordinateOrigin"] = CoordinateOrigin.BOTTOM_LEFT.value

        fasm_file = temp_output_dir / "mirrored.fasm"
        fasm_file.write_text(
            "\n".join(
                _mirror_tile_key(line, num_rows) if _TILE_KEY.match(line) else line
                for line in design.fasm_path.read_text().splitlines()
            )
        )
        spec_file = temp_output_dir / "spec.bin"
        with spec_file.open("wb") as f:
            pickle.dump(spec, f)
        output_bin = temp_output_dir / "output.bin"

        gen_bitstream(str(fasm_file), str(spec_file), str(output_bin))

        assert output_bin.read_bytes() == design.reference.bin.read_bytes()


class TestFullBitstreamIntegrationFaultCases:
    """Fault case integration tests with real test data."""

    def test_empty_fasm_file_produces_valid_output(
        self, real_spec_dict, temp_output_dir
    ) -> None:
        """Empty FASM file should produce valid output with all zeros."""
        spec_file = temp_output_dir / "spec.bin"
        fasm_file = temp_output_dir / "empty.fasm"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        fasm_file.write_text("")

        gen_bitstream(
            str(fasm_file), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        assert output_base.with_suffix(".bin").exists()
        assert output_base.with_suffix(".csv").exists()
        assert output_base.with_suffix(".vh").exists()
        assert output_base.with_suffix(".vhd").exists()

    def test_fasm_file_with_comments_only(
        self,
        real_spec_dict,
        temp_output_dir,
    ) -> None:
        """FASM file with only comments should produce valid output."""
        spec_file = temp_output_dir / "spec.bin"
        fasm_file = temp_output_dir / "comments.fasm"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        fasm_file.write_text("# This is a comment\n# Another comment\n")

        gen_bitstream(
            str(fasm_file), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        assert output_base.with_suffix(".bin").exists()
        assert output_base.with_suffix(".csv").exists()

    def test_spec_file_not_found(self, test_data_dir, temp_output_dir) -> None:
        """Missing spec file should raise FileNotFoundError."""
        spec_file = temp_output_dir / "nonexistent.bin"
        fasm_file = test_data_dir / "sequential_16bit_en" / "top.fasm"
        output_base = temp_output_dir / "output"

        with pytest.raises(FileNotFoundError):
            gen_bitstream(
                str(fasm_file),
                str(spec_file),
                str(output_base.with_suffix(".bin")),
            )

    def test_fasm_file_not_found(self, real_spec_dict, temp_output_dir) -> None:
        """Missing FASM file should raise FileNotFoundError."""
        spec_file = temp_output_dir / "spec.bin"
        fasm_file = temp_output_dir / "nonexistent.fasm"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        with pytest.raises(FileNotFoundError):
            gen_bitstream(
                str(fasm_file), str(spec_file), str(output_base.with_suffix(".bin"))
            )

    def test_fasm_with_invalid_tile_raises_specmissmatch(
        self, real_spec_dict, temp_output_dir
    ) -> None:
        """FASM with tile not in spec should raise SpecMissMatch."""
        from fabulous_bit_gen.custom_exception import SpecMissMatch

        spec_file = temp_output_dir / "spec.bin"
        fasm_file = temp_output_dir / "invalid_tile.fasm"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        fasm_file.write_text("X999Y999.SOME.FEATURE = 1\n")

        with pytest.raises(SpecMissMatch):
            gen_bitstream(
                str(fasm_file), str(spec_file), str(output_base.with_suffix(".bin"))
            )


class TestFullBitstreamIntegrationEdgeCases:
    """Edge case integration tests with real test data."""

    def test_output_file_overwrite(
        self,
        real_spec_dict,
        design,
        temp_output_dir,
    ) -> None:
        """Existing output files should be overwritten."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        output_base.with_suffix(".bin").write_bytes(b"old content")
        output_base.with_suffix(".csv").write_text("old content")

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        assert output_base.with_suffix(".bin").read_bytes() != b"old content"

    def test_bitstream_output_size_reasonable(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """Bitstream output size should be reasonable (not empty, not huge)."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        bitstream_size = output_base.with_suffix(".bin").stat().st_size
        assert bitstream_size > 100
        assert bitstream_size < 10_000_000

    def test_csv_output_has_correct_structure(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """CSV output should have correct structural elements."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        csv_content = output_base.with_suffix(".csv").read_text()

        assert "frame0" in csv_content
        assert "frame19" in csv_content
        assert ",0,32," in csv_content

    def test_vhdl_output_is_valid_package(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """VHDL output should be a valid package structure."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        vhd_content = output_base.with_suffix(".vhd").read_text()

        assert vhd_content.startswith("library IEEE")
        assert "package emulate_bitstream is" in vhd_content
        assert "end package emulate_bitstream" in vhd_content

    def test_verilog_output_has_valid_defines(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """Verilog output should have valid define statements."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        vh_content = output_base.with_suffix(".vh").read_text()

        assert "`define" in vh_content
        assert "640'b" in vh_content

    def test_multiple_sequential_runs(
        self,
        real_spec_dict,
        design,
        temp_output_dir,
    ) -> None:
        """Multiple runs should produce identical output."""
        spec_file = temp_output_dir / "spec.bin"
        output_base1 = temp_output_dir / "output1"
        output_base2 = temp_output_dir / "output2"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base1.with_suffix(".bin"))
        )
        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base2.with_suffix(".bin"))
        )

        assert (
            output_base1.with_suffix(".bin").read_bytes()
            == output_base2.with_suffix(".bin").read_bytes()
        )

    def test_bitstream_header_magic_number(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """Bitstream output should start with the FABulous sync header."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        header = output_base.with_suffix(".bin").read_bytes()[:20]
        assert header == bytes.fromhex("00AAFF01000000010000000000000000FAB0FAB1")

    def test_bitstream_has_desync_at_end(
        self,
        real_spec_dict,
        design,
        temp_output_dir,
    ) -> None:
        """Bitstream output should end with desync frame."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        content = output_base.with_suffix(".bin").read_bytes()
        assert content.endswith(bytes.fromhex("00100000"))


class TestReferenceDataIntegrity:
    """Validate that reference files are structurally correct and non-trivial.

    These tests guard against accidentally zeroed-out or corrupt reference files, which
    would cause the comparison tests to pass vacuously.
    """

    def test_reference_bin_has_sync_header(self, design) -> None:
        """Reference binary must start with the FABulous sync header."""
        header = design.reference.bin.read_bytes()[:20]
        assert header == bytes.fromhex("00AAFF01000000010000000000000000FAB0FAB1")

    def test_reference_bin_has_desync_at_end(self, design) -> None:
        """Reference binary must end with the desync frame."""
        assert design.reference.bin.read_bytes().endswith(bytes.fromhex("00100000"))

    def test_reference_bin_is_nontrivial(self, design) -> None:
        """Reference binary body must contain non-zero bytes (real configuration)."""
        body = design.reference.bin.read_bytes()[20:-4]
        assert any(b != 0 for b in body), "reference bitstream body is all zeros"

    def test_reference_csv_has_frame_rows(self, design) -> None:
        """Reference CSV must contain frame rows, not just headers."""
        text = design.reference.csv.read_text()
        assert "frame0" in text
        assert "frame19" in text

    def test_reference_vhd_is_valid_package(self, design) -> None:
        """Reference VHDL must be a complete package."""
        text = design.reference.vhd.read_text()
        assert "package emulate_bitstream is" in text
        assert "end package emulate_bitstream" in text

    def test_reference_vh_has_defines(self, design) -> None:
        """Reference Verilog must contain at least one `define."""
        assert "`define" in design.reference.vh.read_text()


class TestRegressionSensitivity:
    """Prove the comparison tests would catch a real regression.

    Each test here deliberately produces wrong output and asserts that the result does
    NOT match the reference.  If any of these fail, the corresponding comparison test in
    TestFullBitstreamIntegration is blind to that class of regression.
    """

    def test_empty_fasm_differs_from_reference_binary(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """An empty FASM (all-zero bitstream) must not match the reference binary."""
        spec_file = temp_output_dir / "spec.bin"
        empty_fasm = temp_output_dir / "empty.fasm"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)
        empty_fasm.write_text("")

        gen_bitstream(
            str(empty_fasm), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        assert (
            output_base.with_suffix(".bin").read_bytes()
            != design.reference.bin.read_bytes()
        )

    def test_empty_fasm_differs_from_reference_csv(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """An empty FASM (all-zero CSV) must not match the reference CSV."""
        spec_file = temp_output_dir / "spec.bin"
        empty_fasm = temp_output_dir / "empty.fasm"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)
        empty_fasm.write_text("")

        gen_bitstream(
            str(empty_fasm), str(spec_file), str(output_base.with_suffix(".bin"))
        )

        assert (
            output_base.with_suffix(".csv").read_text()
            != design.reference.csv.read_text()
        )


def _decode_bitstream_to_frame_memory(
    bitstream: bytes,
    num_rows: int,
    num_columns: int,
    max_frames_per_col: int = 20,
    frame_bits_per_row: int = 32,
    frame_select_width: int = 5,
    desync_bit: int = 20,
    sync_header_hex: str = "00AAFF01000000010000000000000000FAB0FAB1",
) -> tuple[dict[tuple[int, int], bytes], list[tuple[int, int]]]:
    """Decode a FABulous binary bitstream into a zero-initialized frame memory map."""
    header = bytes.fromhex(sync_header_hex)
    assert bitstream.startswith(header)

    word_bytes = (frame_bits_per_row + 7) // 8
    frame_bytes = num_rows * word_bytes
    desync_word = 1 << desync_bit
    col_shift = frame_bits_per_row - frame_select_width
    frame_mask = (1 << max_frames_per_col) - 1

    memory: dict[tuple[int, int], bytes] = {
        (col, frame): b"\x00" * frame_bytes
        for col in range(num_columns)
        for frame in range(max_frames_per_col)
    }
    written_frames: list[tuple[int, int]] = []

    pos = len(header)
    found_desync = False
    while pos < len(bitstream):
        word = int.from_bytes(bitstream[pos : pos + word_bytes], "big")
        pos += word_bytes
        if word == desync_word:
            found_desync = True
            break
        col = word >> col_shift
        strobe = word & frame_mask
        assert strobe != 0
        assert (strobe & (strobe - 1)) == 0
        frame_idx = strobe.bit_length() - 1
        data = bitstream[pos : pos + frame_bytes]
        assert len(data) == frame_bytes
        pos += frame_bytes
        memory[(col, frame_idx)] = data
        written_frames.append((col, frame_idx))

    assert found_desync
    assert pos == len(bitstream)
    return memory, written_frames


class TestSparseBitstreamIntegration:
    """Integration tests proving sparse bitstream equivalence on real designs."""

    def test_sparse_bitstream_reconstructs_identical_config_memory(
        self, real_spec_dict, design, temp_output_dir
    ) -> None:
        """Applying a sparse .bin to a zeroed fabric must match the full .bin."""
        spec_file = temp_output_dir / "spec.bin"
        output_base = temp_output_dir / "output"

        with spec_file.open("wb") as f:
            pickle.dump(real_spec_dict, f)

        gen_bitstream(
            str(design.fasm_path),
            str(spec_file),
            str(output_base.with_suffix(".bin")),
            sparse=True,
        )

        ref_bin = design.reference.bin.read_bytes()
        sparse_bin = output_base.with_suffix(".bin").read_bytes()

        assert len(sparse_bin) < len(ref_bin)

        fmt = _resolve_bitstream_format(real_spec_dict)
        num_columns, num_rows = _compute_grid_size(
            {tile: [] for tile in real_spec_dict["TileMap"]}
        )
        emitted_rows = num_rows if fmt.include_border_rows else num_rows - 2

        ref_mem, ref_written = _decode_bitstream_to_frame_memory(
            ref_bin,
            num_rows=emitted_rows,
            num_columns=num_columns,
            max_frames_per_col=fmt.max_frames_per_col,
            frame_bits_per_row=fmt.frame_bits_per_row,
            frame_select_width=fmt.frame_select_width,
            desync_bit=fmt.desync_bit,
            sync_header_hex=fmt.sync_header_hex,
        )
        sparse_mem, sparse_written = _decode_bitstream_to_frame_memory(
            sparse_bin,
            num_rows=emitted_rows,
            num_columns=num_columns,
            max_frames_per_col=fmt.max_frames_per_col,
            frame_bits_per_row=fmt.frame_bits_per_row,
            frame_select_width=fmt.frame_select_width,
            desync_bit=fmt.desync_bit,
            sync_header_hex=fmt.sync_header_hex,
        )

        assert len(ref_written) == num_columns * fmt.max_frames_per_col
        assert 0 < len(sparse_written) < len(ref_written)
        assert sparse_mem == ref_mem

        # Guard against dropping frames whose active FASM features write '0' bits
        # (e.g. 4:1 switchbox muxes encoded as 2'b00).
        zero_mux_frames = {
            "bouncy_spi_screen_standard_fab": (9, 1),
            "bouncy_spi_screen_complex_dff_fab": (3, 5),
        }
        if design.name in zero_mux_frames:
            assert zero_mux_frames[design.name] in sparse_written

        # Non-binary outputs must remain identical to reference files
        for suffix, ref_path in (
            (".csv", design.reference.csv),
            (".vh", design.reference.vh),
            (".vhd", design.reference.vhd),
        ):
            assert (
                output_base.with_suffix(suffix).read_text().strip()
                == ref_path.read_text().strip()
            )
