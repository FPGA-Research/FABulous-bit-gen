"""Tests for the bit_gen command-line interface."""

import subprocess
import sys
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


def test_no_args_prints_the_command_list() -> None:
    result = runner.invoke(app, [])
    assert "genBitstream" in result.output


def test_help_offers_no_shell_completion_options() -> None:
    result = runner.invoke(app, ["--help"])
    assert "--install-completion" not in result.output


def test_unexpected_error_prints_a_plain_traceback(tmp_path: Path) -> None:
    missing = str(tmp_path / "missing")
    code = "from fabulous_bit_gen.cli import bit_gen; bit_gen()"
    result = subprocess.run(
        [sys.executable, "-c", code, "genBitstream", missing, missing, missing],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert result.stderr.startswith("Traceback (most recent call last):")


@pytest.mark.parametrize("args", [["--help"], ["-h"], ["genBitstream", "--help"]])
def test_help_exits_with_code_0(args) -> None:
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "Usage" in result.stdout


@pytest.mark.parametrize(
    "args",
    [["-V"], ["--version"], ["--version", "--help"]],
    ids=["short", "long", "before_help"],
)
def test_version_flag_prints_package_version(args) -> None:
    result = runner.invoke(app, args)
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


@pytest.mark.parametrize("command", ["genBitstream", "-genBitstream"])
@pytest.mark.parametrize("flags", [[], ["--sparse"]], ids=["dense", "sparse"])
def test_entry_point_calls_gen_bitstream(command, flags, mocker, mock_gen) -> None:
    argv = ["bit_gen", command, "test.fasm", "spec.bin", "output.bin", *flags]
    mocker.patch("sys.argv", argv)
    with pytest.raises(SystemExit) as exc_info:
        bit_gen()
    assert exc_info.value.code == 0
    mock_gen.assert_called_once_with(
        Path("test.fasm"), Path("spec.bin"), Path("output.bin"), sparse=bool(flags)
    )


def test_entry_point_leaves_other_arguments_unchanged(mocker, capsys) -> None:
    mocker.patch("sys.argv", ["bit_gen", "--version"])
    with pytest.raises(SystemExit) as exc_info:
        bit_gen()
    assert exc_info.value.code == 0
    assert capsys.readouterr().out == f"bit_gen {version('FABulous-bit-gen')}\n"
