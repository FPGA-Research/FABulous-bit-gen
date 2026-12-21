"""Tests for the wire-format settings read from ``ArchSpecs``."""

import pytest

from fabulous_bit_gen.bitstream_format import resolve_bitstream_format
from fabulous_bit_gen.spec import ArchSpecs

NON_DEFAULT_ARCH_SPECS: list[ArchSpecs] = [
    {"FrameBitsPerRow": 64},
    {"MaxFramesPerCol": 19},
    {"SyncHeaderHex": "A1B2C3D4"},
    {"FrameSelectWidth": 6},
    {"DesyncBit": 21},
    {"IncludeBorderRows": True},
    {"FABulousVersion": "2.0"},
    {"MultiClkDomains": True},
    {"CoordinateOrigin": "bottom_left"},
]


def test_every_arch_specs_key_has_a_non_default_case() -> None:
    """A key added to ``ArchSpecs`` needs a case below."""
    covered = [key for arch_specs in NON_DEFAULT_ARCH_SPECS for key in arch_specs]
    assert sorted(covered) == sorted(ArchSpecs.__annotations__)


@pytest.mark.parametrize(
    "arch_specs", NON_DEFAULT_ARCH_SPECS, ids=lambda a: next(iter(a))
)
def test_arch_specs_key_changes_the_resolved_format(arch_specs: ArchSpecs) -> None:
    """Every key reaches ``BitstreamFormat``."""
    default = resolve_bitstream_format({"ArchSpecs": {}})
    assert resolve_bitstream_format({"ArchSpecs": arch_specs}) != default


def test_unknown_arch_specs_key_raises() -> None:
    """A key that this version does not implement stops generation."""
    arch_specs = {"FrameBitsPerRow": 32, "FrameParityBits": 1}
    with pytest.raises(ValueError, match="FrameParityBits"):
        resolve_bitstream_format({"ArchSpecs": arch_specs})  # ty: ignore[invalid-argument-type]
