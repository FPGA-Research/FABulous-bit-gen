"""Map canonical FASM features onto per-tile configuration bits."""

from fasm_toolkit import FasmFile
from loguru import logger

from fabulous_bit_gen.bitstream_format import BitstreamFormat
from fabulous_bit_gen.custom_exception import SpecMissMatch
from fabulous_bit_gen.spec import BitstreamSpec

_CARRY_MUX_ALIAS: dict[str, str] = {"I0mux": "IOmux", "IOmux": "I0mux"}
"""Both spellings of the LUT carry-in mux config bit, each mapped to the other."""


def apply_fasm_features(
    canonical_fasm: FasmFile,
    spec_dict: BitstreamSpec,
    tile_bits: dict[str, list[int]],
    tile_bits_no_mask: dict[str, list[int]],
    bitstream_format: BitstreamFormat,
) -> tuple[int, dict[str, set[int]]]:
    """Apply FASM features to tile bit arrays in place. Skips CLK features.

    Parameters
    ----------
    canonical_fasm : FasmFile
        Canonical FASM: one width-one, value-one feature per line.
    spec_dict : BitstreamSpec
        Must contain ``TileMap``, ``TileSpecs``, and ``TileSpecs_No_Mask``.
    tile_bits : dict[str, list[int]]
        Masked per-tile bit array, mutated in place.
    tile_bits_no_mask : dict[str, list[int]]
        Unmasked per-tile bit array, mutated in place.
    bitstream_format : BitstreamFormat
        Resolved format settings; version is used to apply compatibility fixes.

    Returns
    -------
    tuple[int, dict[str, set[int]]]
        ``(carry_mux_remaps, touched_bits)`` where ``carry_mux_remaps`` is the
        number of features remapped between the I0mux and IOmux spellings, and
        ``touched_bits`` maps each tile location to the set of masked bit
        indices written by FASM features (regardless of bit value).

    Raises
    ------
    SpecMissMatch
        If a tile location or feature name is missing from the spec.
    """
    # Track which bit indices have already been written for each tile so that
    # overwrites are detected regardless of the bit value.
    touched_bits: dict[str, set[int]] = {tile: set() for tile in tile_bits}
    touched_bits_no_mask: dict[str, set[int]] = {
        tile: set() for tile in tile_bits_no_mask
    }
    carry_mux_remaps = 0

    for feature in canonical_fasm.features():
        feature_str = feature.to_string()
        if "CLK" in feature_str and not bitstream_format.multi_clk_domains:
            continue

        feature_parts = feature_str.split(".")
        if len(feature_parts) < 3:
            raise SpecMissMatch(
                f"Feature '{feature_str}' has fewer than 3 dot-separated parts"
            )
        if len(feature_parts) > 3:
            logger.warning(
                f"Feature '{feature_str}' has {len(feature_parts)} dot-separated "
                "parts; only the first three are used - trailing parts are ignored."
            )
        tile_loc = feature_parts[0]
        feature_name = ".".join((feature_parts[1], feature_parts[2]))

        if tile_loc not in spec_dict["TileMap"]:
            raise SpecMissMatch(
                f"Tile location {tile_loc} not found in the bitstream spec"
            )

        if tile_loc not in spec_dict["TileSpecs"]:
            raise SpecMissMatch(f"Tile location '{tile_loc}' not found in TileSpecs")

        tile_spec = spec_dict["TileSpecs"][tile_loc]
        spec_feature_name = feature_name

        # The LUT carry-in mux bit is spelled I0mux (digit zero) by nextpnr since
        # YosysHQ/nextpnr@ca74f47c3f and IOmux before; fabric templates before
        # FPGA-Research/FABulous#1132 also say IOmux. Either side can be old,
        # independent of FABulousVersion, so accept both spellings both ways.
        if feature_name not in tile_spec and feature_parts[2] in _CARRY_MUX_ALIAS:
            candidate = f"{feature_parts[1]}.{_CARRY_MUX_ALIAS[feature_parts[2]]}"
            if candidate in tile_spec:
                logger.debug(f"Remapping feature '{feature_name}' -> '{candidate}'")
                carry_mux_remaps += 1
                spec_feature_name = candidate

        if spec_feature_name in tile_spec:
            if tile_spec[spec_feature_name]:
                for bit_idx, bit_val in tile_spec[spec_feature_name].items():
                    new_val = int(bit_val)
                    if bit_idx in touched_bits[tile_loc]:
                        logger.warning(
                            f"Bit {bit_idx} of tile {tile_loc} is being overwritten "
                            f"by feature {feature_name} "
                            f"(old value: {tile_bits[tile_loc][bit_idx]}, "
                            f"new value: {new_val})"
                        )
                    touched_bits[tile_loc].add(bit_idx)
                    tile_bits[tile_loc][bit_idx] = new_val
                if tile_loc not in spec_dict["TileSpecs_No_Mask"]:
                    raise SpecMissMatch(
                        f"Tile location '{tile_loc}' not found in TileSpecs_No_Mask"
                    )
                no_mask_spec = spec_dict["TileSpecs_No_Mask"][tile_loc]
                if spec_feature_name not in no_mask_spec:
                    raise SpecMissMatch(
                        f"Feature '{feature_name}' of tile '{tile_loc}' missing "
                        "from TileSpecs_No_Mask"
                    )
                for bit_idx, bit_val in no_mask_spec[spec_feature_name].items():
                    new_val = int(bit_val)
                    if bit_idx in touched_bits_no_mask[tile_loc]:
                        logger.warning(
                            f"Bit {bit_idx} of tile {tile_loc} is being overwritten "
                            f"in the unmasked bitstream by feature {feature_name} "
                            f"(old value: {tile_bits_no_mask[tile_loc][bit_idx]}, "
                            f"new value: {new_val})"
                        )
                    touched_bits_no_mask[tile_loc].add(bit_idx)
                    tile_bits_no_mask[tile_loc][bit_idx] = new_val
        else:
            tile_type = spec_dict["TileMap"][tile_loc]
            raise SpecMissMatch(
                f"Tile type: {tile_type}\n"
                f"with location {tile_loc} and \n"
                f"Feature: {feature_name}\n"
                "found in fasm file was not found in the bitstream spec"
            )
    return carry_mux_remaps, touched_bits
