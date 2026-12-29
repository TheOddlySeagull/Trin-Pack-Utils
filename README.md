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

Copy `utils/pack-utils.example.json` to `pack-utils.json` in the parent pack (keep the config in the parent repository). Set the build targets and enable only the utilities needed for that pack. The configuration is required and every option must be explicit. For skin-only packs, use `1.12.2` and `1.16.5` only.

```sh
python utils/compile.py
python utils/compile.py --versions 1.12.2 1.16.5
python utils/compile.py --versions 1.20.1 --java17-home /path/to/jdk17
python utils/compile.py --release-version 4.5.1
```

`--base-path` selects another pack root, `--config` selects a config file, and `--versions` selects a subset of the configured versions. Use `--java8-home` and `--java17-home` to select separate JDK installations; without these options Gradle inherits the process environment. The existing Gradle wrapper handles actual build tasks and pack-specific metadata. Builds use the correct ID representation for each Minecraft version and restore the original material ID files byte-for-byte, move item textures back and remove only item models created by the utility, including after an ordinary build failure. Specular maps generated when explicitly enabled are kept. Do not edit pack assets during compilation; abruptly killing the process or losing power is not covered by the ID backup recovery. The persistent item manifests support recovery of interrupted item moves/creation.

| Configuration | Notes |
| --- | --- |
| `minecraftVersions` | Explicit list of build targets, e.g. `["1.12.2", "1.16.5"]`. |
| `utilities.convertItemIds` | Required boolean. |
| `utilities.generateItemModels` | Required boolean; only runs for Minecraft 1.20.1. |
| `utilities.generateSpecularMaps` | Required boolean; enable for packs which generate these maps. |
| `utilities.validateJson` | Required boolean. |
| `specularMaps` | All five options shown in the example are required. |

When migrating existing packs, copy their current choices into the config: the Parts Pack does not generate specular maps; the Gramados Expansion Pack excludes `trin_footpather_phase1_rustypatchwork.png`; the Civil Pack V2 uses tolerance `10` and multithreading. Keep every pack's supported Minecraft versions unchanged. Optional cleanup of orphaned specular maps is opt-in to avoid deleting hand-authored textures.

## Release compatibility (full content packs)

`release_compatibility.json` is the shared mapping from build targets to
supported Minecraft versions, grouped by the corresponding mod loader.
It mirrors the existing Parts Pack publication groups, including the 26.1 series.
Only the three existing targets need compiling.

| Build target | Forge | NeoForge |
| --- | --- | --- |
| 1.12.2 | 1.12.2 | — |
| 1.16.5 | 1.16.5, 1.18.2, 1.19.2 | — |
| 1.20.1 | 1.20.1 | 1.21.1, 26.1, 26.1.1, 26.1.2 |

After building all the configured targets of a compatible full content pack,
run from the parent repository:

```sh
python utils/release_metadata.py
```

This reads `pack-utils.json` and the actual JAR filenames in `out/`, then
writes `out/release-compatibility.json` (machine-readable file, target and
loader-to-version mappings) and `out/release-compatibility.md` (release
notes table). There must be exactly one matching JAR per configured target
and no unexpected JARs. It does not rebuild or modify the JARs, call publishing
APIs or change their embedded metadata.

Use only for full content packs whose compatibility has been verified against
this mapping. Skin-only packs and website exports have different requirements;
do not infer their compatibility from this table. Keep the loader-to-version
association when publishing and do not add versions not supported by IV.

## Individual tools

### Minecraft item IDs

```sh
python utils/convert_item_ids.py --target 1.12.2
python utils/convert_item_ids.py --target 1.16.5
```

Select the target Minecraft version explicitly. The converter reads assets from the pack root (`--base-path`, default current directory) and uses the shared `minecraft_id_dictionary.json` next to the script. Only the existing 16 verified dye mappings are included; do not extend the dictionary without checking reversible material IDs. The JSON dictionary can also be consumed by the browser configurator in a later integration.

### Item models (1.20.1)

```sh
python utils/generate_item_models.py generate
python utils/generate_item_models.py move
# Build Minecraft 1.20.1 here.
python utils/generate_item_models.py restore
python utils/generate_item_models.py cleanup
```

Pass `--base-path` when working outside the pack root. All legacy item categories are supported, including nested textures; collisions are rejected before existing assets are overwritten. `.item_png_move_manifest.json` records exact source and destination paths. `.item_model_manifest.json` records only newly created models. Keep both manifests until restoration/cleanup succeeds. Restoration and cleanup require their respective manifests; missing manifests are errors.

### Specular maps

```sh
python utils/generate_specular_maps.py --base-path .
python utils/generate_specular_maps.py --base-path . --noise-tolerance 10 --use-multithreading
python utils/generate_specular_maps.py --base-path . --exclude trin_footpather_phase1_rustypatchwork.png
```

The base path is the pack root; the default is the current directory. The shared colour map preserves alpha and excludes item textures, normal/material/height maps, existing specular maps and pack icons. `--exclude` accepts repeated asset-relative globs or filenames. Existing specular maps are preserved unless `--override-existing` is passed. Use `--cleanup-orphans` explicitly to remove maps whose source does not exist.

### JSON validation

```sh
python utils/validate_json.py mccore/src/main/resources/assets --quiet
python utils/validate_json.py mccore/src/main/resources/assets --no-comments
```

By default, the validator handles line and block comments outside JSON strings, preserving diagnostic line/column positions. It returns non-zero on invalid JSON. It checks JSON syntax, not the complete IV schema or cross-pack references.

### Wheel effects (manual maintenance only)

```sh
python utils/generate_wheel_effects.py --profile wheel-effects.json "path/to/wheel.json" "path/to/wheels"
```

Select files or directories and a pack asset profile explicitly. The generator
owns the existing `rendering.particles` and `rendering.sounds` arrays on
conventional `ground_wheel` parts; it skips bicycle wheels and other part types.
It generates native puncture smoke, block-textured debris, skid smoke, surface
rolling/skidding loops, four landing impact tiers, distance-spaced marks and wet
spray. Particle sizes, landing volume and pitch use the wheel dimensions. All other JSON data is preserved.

The profile supplies `roadRollingSound`, `surfaceRollingSounds` (material to
sound map), `surfaceSkidSounds` (material to sound map), `waterRollingSound`,
`landingSounds` (arrays of sound names for `soft`, `light`, `heavy`, `severe`),
`skidMarkTexture`, `rainMarkTexture` and `splashTextures`. References must
exist in the installed packs; the tool never copies or downloads assets.
Generated definitions are committed with the pack and not generated automatically
at compile time. Running the tool again with the same profile leaves files unchanged.

### Damage animations (manual maintenance only)

```sh
python utils/vehicle_damager.py mccore/src/main/resources/assets/iv_tcp_v3_civil/jsondefs/vehicles
```

Supports a single file or directory; optional `--seed` stabilizes randomly chosen rotations. Invalid damage pivots are removed; unchanged files are not rewritten. This utility intentionally changes source vehicle definitions and is **not** run automatically by the compiler.

## Tests

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Tests use temporary sample pack trees and simulate successful and failed Gradle calls; they do not compile full Trin packs. The GitHub Actions test workflow also runs these checks. Real pack CI integration and in-game verification belong to the parent repositories.
