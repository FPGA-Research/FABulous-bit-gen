"""Command-line interface for FABulous bitstream generation."""

import sys
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer

from fabulous_bit_gen.bit_gen import gen_bitstream

LEGACY_COMMAND = "-genBitstream"

app = typer.Typer(
    name="bit_gen",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)


def _print_version(requested: bool) -> None:
    if requested:
        typer.echo(f"bit_gen {version('FABulous-bit-gen')}")
        raise typer.Exit


@app.callback()
def main(
    show_version: Annotated[  # noqa: ARG001
        bool,
        typer.Option(
            "--version",
            "-V",
            callback=_print_version,
            is_eager=True,
            help="Print the installed version and exit.",
        ),
    ] = False,
) -> None:
    """FABulous bitstream generation tool."""


@app.command(
    "genBitstream",
    epilog=(
        "Example: bit_gen genBitstream build/design.fasm "
        "../.FABulous/bitStreamSpec.bin build/design.bin"
    ),
)
def gen_bitstream_command(
    fasm_file: Annotated[Path, typer.Argument(help="Input FASM file.")],
    spec_file: Annotated[
        Path, typer.Argument(help="FABulous bitstream spec (pickled .bin).")
    ],
    output_file: Annotated[
        Path,
        typer.Argument(
            help="Output bitstream path; .csv, .vh and .vhd are written beside it."
        ),
    ],
    sparse: Annotated[
        bool,
        typer.Option(
            "--sparse",
            help=(
                "Omit frames untouched by any FASM feature from the .bin output. "
                "Frames with zero-valued functional bits are kept. "
                ".csv, .vh and .vhd outputs are unchanged."
            ),
        ),
    ] = False,
) -> None:
    """Generate a bitstream from a FASM file and a FABulous bitstream spec."""
    gen_bitstream(fasm_file, spec_file, output_file, sparse=sparse)


def bit_gen() -> None:
    """Run the CLI, accepting the legacy ``-genBitstream`` command spelling."""
    args = sys.argv[1:]
    if args[:1] == [LEGACY_COMMAND]:
        args[0] = "genBitstream"
    app(args=args, prog_name="bit_gen")
