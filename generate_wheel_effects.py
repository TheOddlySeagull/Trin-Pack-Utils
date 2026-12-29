"""Generate native IV particles for explicitly selected road wheel definitions."""
import argparse
import json
import re
from pathlib import Path

LOOSE_MATERIALS = ("dirt", "grass", "gravel", "sand", "snow")


def visible(variable, minimum=1.0, maximum=1.0):
    return {
        "animationType": "visibility",
        "variable": variable,
        "clampMin": minimum,
        "clampMax": maximum,
    }


def wheel_particles(height, width):
    # The wheel origin is at its hub. Spawn just above the contact patch.
    contact = [0.0, round(0.10 - height / 2, 4), 0.0]
    debris_scale = round(max(0.8, min(2.0, width * 3)), 2)
    smoke_scale = round(max(1.0, min(4.0, width * 5)), 2)
    moving = [
        visible("ground_onground"),
        visible("ground_isflat", 0.0, 0.0),
        visible("speed", 5.0, 65535.0),
    ]

    # Preserve the native puncture smoke used by Trin road wheels.
    particles = [{
        "type": "smoke",
        "quantity": 1,
        "duration": 10,
        "scale": 4.0,
        "color": "FFFFFF",
        "initialVelocity": [0.0, -0.15, 0.0],
        "activeAnimations": [visible("ground_isflat")],
    }]

    for material in LOOSE_MATERIALS:
        particles.append({
            "type": "break",
            "getBlockPropertiesFromGround": True,
            "useBlockColor": True,
            "spawnEveryTick": True,
            "spawningOrientation": "entity",
            "renderingOrientation": "player",
            "quantity": 1,
            "duration": 12,
            "scale": debris_scale,
            "pos": contact,
            "initialVelocity": [0.0, 0.7, -0.5],
            "spreadRandomness": [0.35, 0.25, 0.25],
            "activeAnimations": [
                *moving,
                visible(f"ground_blockmaterial_{material}"),
            ],
        })

    particles.append({
        "type": "smoke",
        "spawnEveryTick": True,
        "spawningOrientation": "entity",
        "renderingOrientation": "player",
        "quantity": 1,
        "duration": 16,
        "scale": smoke_scale,
        "toScale": round(smoke_scale * 1.6, 2),
        "color": "D0D0D0",
        "transparency": 0.55,
        "fadeOutTransparencyTime": 10,
        "ignoreCollision": True,
        "pos": contact,
        "initialVelocity": [0.0, 0.15, -0.1],
        "activeAnimations": [
            *moving,
            visible("ground_skidding"),
            *[visible(f"ground_blockmaterial_{material}", 0.0, 0.0)
              for material in (*LOOSE_MATERIALS, "water", "lava", "ice")],
        ],
    })
    return particles


def generate(path):
    source = path.read_text(encoding="utf-8")
    definition = json.loads(source)
    if definition.get("generic", {}).get("type") != "ground_wheel":
        return False

    ground = definition["ground"]
    if not ground["isWheel"] or ground["height"] <= 0 or ground["width"] <= 0:
        raise ValueError(f"{path}: expected positive road wheel dimensions")
    particles = wheel_particles(ground["height"], ground["width"])
    if definition["rendering"]["particles"] == particles:
        return False

    # Replace only the existing particle array; preserve hand-formatted JSON
    # everywhere else. Verify the splice changes no other data.
    matches = list(re.finditer(r'(?m)^([ \t]*)"particles"\s*:\s*', source))
    if len(matches) != 1:
        raise ValueError(f"{path}: expected one rendering.particles array")
    match = matches[0]
    start = match.end()
    _, length = json.JSONDecoder().raw_decode(source[start:])
    indent = match.group(1)
    replacement = json.dumps(particles, indent=2).replace("\n", "\n" + indent)
    updated = source[:start] + replacement + source[start + length:]
    definition["rendering"]["particles"] = particles
    if json.loads(updated) != definition:
        raise ValueError(f"{path}: unexpected change outside rendering.particles")
    path.write_text(updated, encoding="utf-8")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+", help="Wheel JSON files or directories")
    args = parser.parse_args()
    files = set()
    for path in args.paths:
        if path.is_dir():
            files.update(path.rglob("*.json"))
        elif path.is_file():
            files.add(path)
        else:
            parser.error(f"Path does not exist: {path}")
    if not files:
        parser.error("No JSON files selected")
    changed = sum(generate(path) for path in sorted(files))
    print(f"Updated {changed} wheel definitions.")


if __name__ == "__main__":
    main()
