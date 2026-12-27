# Trin Pack Utils

Shared build and maintenance tools for Trin Immersive Vehicles content packs. Use this repository as a Git submodule; run the commands from the **parent pack repository**, not from the submodule directory.

## Setup

Requires Python 3.10+ and Pillow. For compiling, install the Java versions and Gradle wrapper required by the target pack (JDK 8 for 1.12.2/1.16.5 and JDK 17 for 1.20.1).

```sh
git submodule add https://github.com/TheOddlySeagull/Trin-Pack-Utils.git utils
python -m pip install -r utils/requirements.txt
```

For an existing checkout, run `git submodule update --init --recursive`. In CI, use `actions/checkout` with `submodules: recursive`. Each pack pins a utilities commit, so updating the submodule is an explicit, testable change.

## Configuration and compilation

Copy `utils/pack-utils.example.json` to `pack-utils.json` in the parent pack (keep the config in the parent repository). Set the supported versions and enable only the utilities needed for that pack. By default, `compile.py` detects the existing Forge modules, converts IDs, generates modern item models for 1.20.1, and does not generate specular maps or validate JSON unless enabled. For skin-only packs, use `1.12.2` and `1.16.5` only.

```sh
python utils/compile.py
python utils/compile.py --versions 1.12.2 1.16.5
python utils/compile.py --versions 1.20.1 --java17-home /path/to/jdk17
python utils/compile.py --release-version 4.5.1
```

`--base-path` selects another pack root, `--config` selects another JSON config, and `--skip-1165` remains available for compatibility. `JAVA8_HOME` and `JAVA17_HOME` (or `--java8-home` / `--java17-home`) select separate JDK installations; otherwise the configured system Java is used. The existing Gradle wrapper handles actual build tasks and pack-specific metadata. Builds use the correct ID representation for each Minecraft version and restore the original material ID files byte-for-byte, move item textures back and remove only item models created by the utility, including after an ordinary build failure. Specular maps generated when explicitly enabled are kept. Do not edit pack assets during compilation; abruptly killing the process or losing power is not covered by the ID backup recovery. The persistent item manifests support recovery of interrupted item moves/creation.

| Configuration | Notes |
| --- | --- |
| `minecraftVersions` | Explicit list, e.g. `["1.12.2", "1.16.5"]`; omit to detect installed Forge modules. |
| `utilities.convertItemIds` | Defaults to `true`. |
| `utilities.generateItemModels` | Defaults to `true`, only run for Minecraft 1.20.1. |
| `utilities.generateSpecularMaps` | Defaults to `false`. Enable for packs which generate these maps. |
| `utilities.validateJson` | Defaults to `false`. Enable after validating the existing pack. |
| `specularMaps` | Options for tolerance, multithreading, overrides, exclusions and cleanup. |

When migrating existing packs, copy their current choices into the config: the Parts Pack does not generate specular maps; the Gramados Expansion Pack excludes `trin_footpather_phase1_rustypatchwork.png`; the Civil Pack V2 uses tolerance `10` and multithreading. Keep every pack's supported Minecraft versions unchanged. Optional cleanup of orphaned specular maps is opt-in to avoid deleting hand-authored textures.

## Individual tools

### Minecraft item IDs

```sh
python utils/1-12-2_1-16-5_ID_transformer.py --reverse
python utils/1-12-2_1-16-5_ID_transformer.py
```

Reverse converts to Minecraft 1.12.2; forward converts to 1.16.5/1.20.1. The default assets directory is relative to the parent working directory, whereas the dictionary is resolved relative to the script itself. Both can still be passed as positional arguments. Only the existing 16 verified dye mappings are included; do not extend the dictionary without checking reversible material IDs. The JSON dictionary can also be consumed by the browser configurator in a later integration.

### Item models (1.20.1)

```sh
python utils/generate_item_models.py --mode generate-json
python utils/generate_item_models.py --mode move-png
# Build Minecraft 1.20.1 here.
python utils/generate_item_models.py --mode move-png --revert
python utils/generate_item_models.py --mode cleanup
```

Pass `--base-path` when working outside the pack root. All legacy item categories are supported, including nested textures; collisions are rejected before existing assets are overwritten. `.item_png_move_manifest.json` records exact source and destination paths. `.item_model_manifest.json` records only newly created models. Keep both manifests until restoration/cleanup succeeds. Without a manifest, the tool intentionally does not guess legacy texture directories or delete arbitrary JSON models. Existing generated assets from older versions of the script without manifests must be inspected and cleaned manually.

### Specular maps

```sh
python utils/generate_specular_maps.py --base-path .
python utils/generate_specular_maps.py --base-path . --noise-tolerance 10 --use-multithreading
python utils/generate_specular_maps.py --base-path . --exclude trin_footpather_phase1_rustypatchwork.png
```

The base path may be the pack root or its assets directory. The default is the current directory (or legacy `BASE_PATH` environment variable). The shared colour map preserves alpha and excludes item textures, normal/material/height maps, existing specular maps and pack icons. `--exclude` accepts repeated asset-relative globs or filenames. Existing specular maps are preserved unless `--override-existing` is passed. Use `--cleanup-orphans` explicitly to remove maps whose source does not exist.

### JSON validation

```sh
python utils/validate_json.py mccore/src/main/resources/assets --quiet
python utils/validate_json.py mccore/src/main/resources/assets --no-comments
```

By default, the validator handles line and block comments outside JSON strings, preserving diagnostic line/column positions. It returns non-zero on invalid JSON. It checks JSON syntax, not the complete IV schema or cross-pack references.

### Damage animations (manual maintenance only)

```sh
python utils/vehicle_damager.py --folder_path mccore/src/main/resources/assets/iv_tcp_v3_civil/jsondefs/vehicles
```

`model_damaged.py` is a compatibility entry point for the same implementation. Supports a single file or directory; optional `--seed` stabilizes randomly chosen rotations. Invalid damage pivots are removed; unchanged files are not rewritten. This utility intentionally changes source vehicle definitions and is **not** run automatically by the compiler.

## Tests

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Tests use temporary sample pack trees and simulate successful and failed Gradle calls; they do not compile full Trin packs. The GitHub Actions test workflow also runs these checks. Real pack CI integration and in-game verification belong to the parent repositories.
