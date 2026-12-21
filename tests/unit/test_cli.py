"""Tests for the bit_gen command-line interface."""

from importlib.metadata import version
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fabulous_bit_gen.cli import app, bit_gen

runner = CliRunner()

VALID_PATHS = [
    ("test.fasm", "spec.bin", "output.bin"),
    ("test-file_v1.fasm", "spec_file.bin", "out_v2.bin"),
    ("test.v1.fasm", "spec.v2.bin", "out.v3.bin"),
    ("a" * 255 + ".fasm", "spec.bin", "output.bin"),
    ("test_\u03b1\u03b2\u03b3.fasm", "spec.bin", "output.bin"),
]


@pytest.fixture
def mock_gen(mocker):
    return mocker.patch("fabulous_bit_gen.cli.gen_bitstream")


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["genBitstream"],
        ["genBitstream", "spec.bin", "output.bin"],
        ["genBitstream", "test.fasm"],
        ["genBitstream", "test.fasm", "spec.bin"],
        ["genBitstream", "-flag", "spec.bin", "output.bin"],
        ["genBitstream", "test.fasm", "-flag", "output.bin"],
        ["genBitstream", "test.fasm", "spec.bin", "-flag"],
        ["genBitstream", "test.fasm", "spec.bin", "output.bin", "extra"],
        ["unknownCommand"],
    ],
)
def test_invalid_args_exit_with_usage_error(args, mock_gen) -> None:
    result = runner.invoke(app, args)
    assert result.exit_code == 2, result.output
    mock_gen.assert_not_called()


@pytest.mark.parametrize("args", [["--help"], ["-h"], ["genBitstream", "--help"]])
def test_help_exits_with_code_0(args) -> None:
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "Usage" in result.stdout


@pytest.mark.parametrize("flag", ["-V", "--version"])
def test_version_flag_prints_package_version(flag) -> None:
    result = runner.invoke(app, [flag])
    assert result.exit_code == 0, result.output
    assert result.stdout == f"bit_gen {version('FABulous-bit-gen')}\n"


@pytest.mark.parametrize("paths", VALID_PATHS)
def test_valid_args_call_gen_bitstream(paths, mock_gen) -> None:
    result = runner.invoke(app, ["genBitstream", *paths])
    assert result.exit_code == 0, result.output
    mock_gen.assert_called_once_with(*map(Path, paths), sparse=False)


@pytest.mark.parametrize(
    "args",
    [
        ["genBitstream", "test.fasm", "spec.bin", "output.bin", "--sparse"],
        ["genBitstream", "--sparse", "test.fasm", "spec.bin", "output.bin"],
    ],
)
def test_sparse_flag_forwarded(args, mock_gen) -> None:
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    mock_gen.assert_called_once_with(
        Path("test.fasm"), Path("spec.bin"), Path("output.bin"), sparse=True
    )


@pytest.mark.parametrize(
    ("argv", "sparse"),
    [
        (["bit_gen", "-genBitstream", "test.fasm", "spec.bin", "output.bin"], False),
        (
            [
                "bit_gen",
                "-genBitstream",
                "test.fasm",
                "spec.bin",
                "output.bin",
                "--sparse",
            ],
            True,
        ),
    ],
)
def test_legacy_command_spelling_calls_gen_bitstream(
    argv, sparse, mocker, mock_gen
) -> None:
    mocker.patch("sys.argv", argv)
    with pytest.raises(SystemExit) as exc_info:
        bit_gen()
    assert exc_info.value.code == 0
    mock_gen.assert_called_once_with(
        Path("test.fasm"), Path("spec.bin"), Path("output.bin"), sparse=sparse
    )
