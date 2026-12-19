"""Typed view of the spec pickle that FABulous ``gen_bitstream_spec`` writes."""

from typing import Literal, Required, TypedDict

type TileFeatureBits = dict[str, dict[int, str]]
"""Feature name to ``{bit index: "0" | "1"}`` for one tile."""


class ArchSpecs(TypedDict, total=False):
    """Bitstream wire-format keys; each falls back to its module default."""

    FrameBitsPerRow: int
    MaxFramesPerCol: int
    SyncHeaderHex: str
    FrameSelectWidth: int
    DesyncBit: int
    IncludeBorderRows: bool
    FABulousVersion: str
    MultiClkDomains: bool
    CoordinateOrigin: str


type ArchSpecKey = Literal[
    "FrameBitsPerRow",
    "MaxFramesPerCol",
    "SyncHeaderHex",
    "FrameSelectWidth",
    "DesyncBit",
    "IncludeBorderRows",
    "FABulousVersion",
    "MultiClkDomains",
    "CoordinateOrigin",
]


class SpecFormatKeys(ArchSpecs, total=False):
    """Format keys of a spec, read from ``ArchSpecs`` first, then the top level."""

    ArchSpecs: ArchSpecs


class BitstreamSpec(SpecFormatKeys, total=False):
    """Unpickled FABulous bitstream spec, as FABulous gen_bitstream_spec writes it."""

    TileMap: Required[dict[str, str]]
    TileSpecs: Required[dict[str, TileFeatureBits]]
    TileSpecs_No_Mask: Required[dict[str, TileFeatureBits]]
    FrameMap: Required[dict[str, dict[int, str]]]
