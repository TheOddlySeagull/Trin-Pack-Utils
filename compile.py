"""Compile a Trin pack using shared utilities from its submodule."""
import argparse
import os
import subprocess
import sys
import tempfile
import shutil
import json
from pathlib import Path
import convert_item_ids as ids

import generate_item_models as models
import validate_json

UTILS = Path(__file__).resolve().parent
VERSIONS = {"1.12.2": ("1122", "8"), "1.16.5": ("1165", "8"), "1.20.1": ("1201", "17")}

def read_config(root, config_path=None):
    path = Path(config_path) if config_path else root / "pack-utils.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_config(data)
    return data


def require_keys(data, keys, label):
    if not isinstance(data, dict) or set(data) != set(keys):
        raise ValueError(f"{label} must contain exactly: {', '.join(keys)}")


def validate_config(data):
    require_keys(data, ("minecraftVersions", "utilities", "specularMaps"), "Configuration")
    versions = data["minecraftVersions"]
    if (not isinstance(versions, list) or not versions
            or any(v not in VERSIONS for v in versions) or len(set(versions)) != len(versions)):
        raise ValueError("minecraftVersions must list distinct supported Minecraft versions")
    utilities = data["utilities"]
    require_keys(utilities, ("validateJson", "convertItemIds", "generateSpecularMaps", "generateItemModels"), "utilities")
    if any(type(value) is not bool for value in utilities.values()):
        raise ValueError("Every utilities option must be a boolean")
    options = data["specularMaps"]
    require_keys(options, ("noiseTolerance", "overrideExisting", "multithreading", "cleanupOrphans", "exclude"), "specularMaps")
    if type(options["noiseTolerance"]) is not int or not 0 <= options["noiseTolerance"] <= 255:
        raise ValueError("noiseTolerance must be an integer between 0 and 255")
    if any(type(options[key]) is not bool for key in ("overrideExisting", "multithreading", "cleanupOrphans")):
        raise ValueError("Specular map switches must be booleans")
    if not isinstance(options["exclude"], list) or not all(isinstance(v, str) for v in options["exclude"]):
        raise ValueError("specularMaps.exclude must be a list of strings")


def select_versions(root, settings, requested=None):
    validate_config(settings)
    configured = settings["minecraftVersions"]
    versions = configured if requested is None else requested
    if not versions or any(v not in configured for v in versions) or len(set(versions)) != len(versions):
        raise ValueError("Select distinct versions from minecraftVersions")
    versions = [v for v in VERSIONS if v in versions]
    for version in versions:
        code, _ = VERSIONS[version]
        if not (root / f"mcinterfaceforge{code}").is_dir():
            raise FileNotFoundError(f"Missing Forge module for Minecraft {version}")
    return versions


def gradle_exec(root, version, release_version=None, java_homes=None):
    code, java = VERSIONS[version]
    wrapper = root / ("gradlew.bat" if os.name == "nt" else "gradlew")
    env = os.environ.copy()
    java_home = java_homes.get(java) if java_homes is not None else None
    if java_home:
        env["JAVA_HOME"] = str(Path(java_home).expanduser().resolve())
        env["PATH"] = str(Path(env["JAVA_HOME"]) / "bin") + os.pathsep + env.get("PATH", "")
    args = [str(wrapper), "--no-daemon"]
    if release_version:
        args.append(f"-PreleaseVersion={release_version}")
    args.append(f"buildForge{code}")
    subprocess.run(args, cwd=root, env=env, check=True)


def run_specular(root, options):
    command = [sys.executable, str(UTILS / "generate_specular_maps.py"), "--base-path", str(root), "--noise-tolerance", str(options["noiseTolerance"])]
    for key, flag in (("overrideExisting", "--override-existing"), ("multithreading", "--use-multithreading"), ("cleanupOrphans", "--cleanup-orphans")):
        if options[key]:
            command.append(flag)
    for pattern in options["exclude"]:
        command.extend(["--exclude", pattern])
    subprocess.run(command, cwd=root, check=True)


def build(root, versions, settings, release_version=None, java_homes=None):
    root = Path(root).resolve()
    assets = models.assets_path(root)
    wrapper = root / ("gradlew.bat" if os.name == "nt" else "gradlew")
    if not wrapper.is_file():
        raise FileNotFoundError(f"Gradle wrapper not found: {wrapper}")
    if any((root / manifest).exists() for manifest in (models.MOVE_MANIFEST, models.MODEL_MANIFEST)):
        raise FileExistsError("Unfinished item preparation; restore/clean its manifests before compiling.")
    validate_config(settings)
    utilities = settings["utilities"]
    if utilities["validateJson"]:
        if validate_json.main([str(assets), "--quiet"]):
            raise ValueError("Asset JSON validation failed")
    if utilities["generateSpecularMaps"]:
        run_specular(root, settings["specularMaps"])

    convert = utilities["convertItemIds"]
    prepare_items = utilities["generateItemModels"]
    if convert:
        replacements, filetypes = ids.load_dictionary(ids.DEFAULT_DICTIONARY)
    else:
        replacements, filetypes = {}, []

    # Back up only source files the ID converter will actually touch. Preserve
    # their original bytes (even mixed legacy/modern IDs and CRLF line endings).
    # The item utilities separately journal their model creation and PNG moves.
    with tempfile.TemporaryDirectory(prefix="trin-pack-build-") as temp:
        backups = []
        for path in ids.iter_files(assets, filetypes):
            original = path.read_bytes()
            if any(ids.transform(original, replacements, reverse) != original for reverse in (False, True)):
                backup = Path(temp) / path.relative_to(assets)
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, backup)
                backups.append((path, backup))
        try:
            for version in versions:
                print(f"Building Minecraft {version}...", flush=True)
                if convert:
                    ids.process_directory(assets, replacements, filetypes, reverse=version == "1.12.2")
                if version == "1.20.1" and prepare_items:
                    models.generate_models(root)
                    models.move_item_pngs(root)
                gradle_exec(root, version, release_version, java_homes)
        finally:
            # Always attempt every restoration, including after Gradle failure.
            cleanup_errors = []
            for manifest, action in ((models.MOVE_MANIFEST, lambda: models.move_item_pngs(root, True)), (models.MODEL_MANIFEST, lambda: models.cleanup_models(root))):
                if (root / manifest).exists():
                    try:
                        action()
                    except Exception as error:
                        cleanup_errors.append(str(error))
            for path, backup in backups:
                try:
                    if not path.exists() or path.read_bytes() != backup.read_bytes():
                        shutil.copy2(backup, path)
                except OSError as error:
                    cleanup_errors.append(str(error))
            if cleanup_errors:
                raise RuntimeError("Asset restoration failed: " + "; ".join(cleanup_errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-path", type=Path, default=Path.cwd(), help="Pack repository root")
    parser.add_argument("--config", type=Path, help="Pack configuration (default: pack-utils.json in root)")
    parser.add_argument("--versions", nargs="+", choices=VERSIONS, help="Build a subset of configured versions")
    parser.add_argument("--release-version", help="Pass -PreleaseVersion to Gradle")
    parser.add_argument("--java8-home", type=Path)
    parser.add_argument("--java17-home", type=Path)
    args = parser.parse_args()
    root = args.base_path.resolve()
    try:
        settings = read_config(root, args.config)
        versions = select_versions(root, settings, args.versions)
        build(root, versions, settings, args.release_version, {"8": args.java8_home, "17": args.java17_home})
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Error: {error}\n")
    print("Build complete; original item textures, item models and material IDs restored.")


if __name__ == "__main__":
    main()
