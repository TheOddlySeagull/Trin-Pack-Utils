"""Describe existing full-content-pack JARs for release publication."""
import argparse
import json
from pathlib import Path

from compile import read_config

COMPATIBILITY = Path(__file__).with_name("release_compatibility.json")


def describe_jars(root):
    root = Path(root)
    targets = read_config(root)["minecraftVersions"]
    compatibility = json.loads(COMPATIBILITY.read_text(encoding="utf-8"))
    jars = []
    for target in targets:
        matches = sorted((root / "out").glob(f"*-{target}-*.jar"))
        if len(matches) != 1 or not matches[0].is_file():
            raise ValueError(f"Expected exactly one JAR for {target}, found {len(matches)}")
        jars.append({
            "file": matches[0].name,
            "buildTarget": target,
            "compatibility": compatibility[target],
        })
    if {jar["file"] for jar in jars} != {p.name for p in (root / "out").glob("*.jar")}:
        raise ValueError("Unexpected JARs in out/")
    return jars


def write_metadata(root):
    jars = describe_jars(root)
    output = Path(root) / "out"
    (output / "release-compatibility.json").write_text(
        json.dumps(jars, indent=4) + "\n", encoding="utf-8"
    )
    lines = ["## Minecraft compatibility", "", "| JAR | Mod loader | Minecraft versions |", "| --- | --- | --- |"]
    for jar in jars:
        for loader, versions in jar["compatibility"].items():
            lines.append(f"| `{jar['file']}` | {loader} | {', '.join(versions)} |")
    (output / "release-compatibility.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-path", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        write_metadata(args.base_path)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
