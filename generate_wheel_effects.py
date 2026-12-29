"""Generate IV wheel sounds and particles from an explicit pack asset profile."""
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


def absent(variable):
    return visible(variable, 0.0, 0.0)


def material_condition(material):
    return visible(f"ground_blockmaterial_{material}")


def exclude_materials(materials):
    return [absent(f"ground_blockmaterial_{material}") for material in materials]


def slipping():
    return {**visible("slip", 3.0, 65535.0), "absolute": True}


def landing_sounds(profile, width):
    # Layer soft and light impacts, and cover the full range of harder falls.
    # Gains are capped per wheel; the severity changes the sample, not physics.
    tiers = (
        ("soft", -1.0, -0.1, 0.18, 0.12),
        ("light", -4.5, -0.1, 0.10, 0.23),
        ("heavy", -7.5, -4.5, 0.065, 0.32),
        ("severe", -32767.0, -7.5, 0.06, 0.40),
    )
    gain_factor = max(0.65, min(1.0, 0.65 + width * 0.7))
    pitch_center = max(0.85, min(1.1, 1.15 - width * 0.4))
    sounds = []
    for tier, minimum, maximum, gain, cap in tiers:
        variants = profile["landingSounds"][tier]
        sounds.append({
            "name": variants[0],
            "soundVariations": variants,
            "looping": False,
            "activeAnimations": [
                visible("vertical_speed", minimum, maximum),
                visible("ground_onground"),
            ],
            "volumeAnimations": [{
                "animationType": "translation",
                "variable": "vertical_speed",
                "axis": [0.0, round(-gain * gain_factor, 4), 0.0],
                "clampMin": 0.0,
                "clampMax": round(cap * gain_factor, 3),
            }],
            "pitchAnimations": [{
                "animationType": "translation",
                "variable": "random",
                "axis": [0.0, 0.2, 0.0],
                "offset": round(pitch_center - 0.1, 3),
            }],
            "minDistance": 0,
            "minDistanceVolume": 1.0,
            "middleDistance": 8,
            "middleDistanceVolume": 0.5,
            "maxDistance": 18,
            "maxDistanceVolume": 0.0,
        })
    return sounds


def wheel_sounds(profile, width):
    moving = [
        visible("ground_onground"),
        visible("speed", 3.0, 65535.0),
        absent("ground_isflat"),
        absent("blockmaterial_water"),
    ]
    rolling = profile["surfaceRollingSounds"]
    skidding = profile["surfaceSkidSounds"]

    def loop(name, conditions, skid=False, gain=0.20):
        variable = "slip" if skid else "speed"
        return {
            "name": name,
            "looping": True,
            "activeAnimations": conditions,
            "volumeAnimations": [{
                "animationType": "translation",
                "variable": variable,
                "axis": [0.0, 0.015 if skid else 0.008, 0.0],
                "absolute": True,
                "clampMin": 0.0,
                "clampMax": gain,
            }],
            "pitchAnimations": [{
                "animationType": "translation",
                "variable": variable,
                "axis": [0.0, 0.004, 0.0],
                "absolute": True,
                "offset": 0.8,
                "clampMin": 0.8,
                "clampMax": 1.3,
            }],
            "minDistance": 0,
            "minDistanceVolume": 1.0,
            "middleDistance": 8,
            "middleDistanceVolume": 0.25,
            "maxDistance": 24,
            "maxDistanceVolume": 0.0,
        }

    # One rolling loop per wheel, and one additional loop when it loses grip.
    sounds = [
        {
            "name": "mts:wheel_blowout",
            "activeAnimations": [visible("ground_isflat")],
        },
        {
            "name": "mts:wheel_striking",
            "activeAnimations": [visible("ground_contacted")],
            "forceSound": True,
        },
        loop(profile["roadRollingSound"],
             [*moving, *exclude_materials((*rolling, "water", "lava"))],
             gain=0.14),
        *[loop(name, [*moving, material_condition(material)])
          for material, name in rolling.items()],
        loop(profile["waterRollingSound"], [
            visible("speed", 3.0, 65535.0),
            visible("blockmaterial_water"),
        ], gain=0.18),
        loop("mts:wheel_skidding", [
            *moving, slipping(), *exclude_materials((*skidding, "water", "lava")),
        ], skid=True, gain=0.24),
        *[loop(name, [*moving, slipping(), material_condition(material)],
               skid=True, gain=0.20)
          for material, name in skidding.items()],
    ]
    return [*sounds, *landing_sounds(profile, width)]


def wheel_particles(height, width, profile):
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
    # Distance-spaced decals remain in the world rather than following wheels.
    mark_pos = [0.0, round(0.018 - height / 2, 4), 0.0]
    hard_ground = exclude_materials((*LOOSE_MATERIALS, "water", "lava", "ice", "leaves", "wool"))
    dry_contact = [*moving, absent("blockmaterial_water"), *hard_ground]

    def mark(texture, conditions, duration, opacity):
        return {
            "type": "generic",
            "spawningOrientation": "world",
            "renderingOrientation": "fixed",
            "quantity": 1,
            "distance": round(max(0.22, min(0.5, width)), 3),
            "duration": duration,
            "transparency": opacity,
            "fadeOutTransparencyTime": min(30, duration),
            "scale": round(width, 3),
            "ignoreCollision": True,
            "texture": texture,
            "pos": mark_pos,
            "rot": [-90.0, 0.0, 0.0],
            "initialVelocity": [0.0, 0.0, 0.0],
            "spreadRandomness": [0.0, 0.0, 0.0],
            "movementVelocity": [0.0, 0.0, 0.0],
            "activeAnimations": conditions,
        }

    def splash(conditions):
        return {
            "type": "generic",
            "spawnEveryTick": True,
            "spawningOrientation": "entity",
            "renderingOrientation": "player",
            "quantity": 1,
            "duration": 12,
            "scale": round(max(0.6, width * 2), 2),
            "fadeOutScaleTime": 7,
            "ignoreCollision": True,
            "textureList": profile["splashTextures"],
            "randomTexture": True,
            "pos": contact,
            "initialVelocity": [0.0, 0.9, -0.5],
            "spreadRandomness": [0.55, 0.4, 0.35],
            "movementVelocity": [0.0, -0.025, 0.0],
            "activeAnimations": conditions,
        }

    rainy = visible("rain_strength", 0.1, 2.0)
    particles.extend([
        mark(profile["skidMarkTexture"], [*dry_contact, slipping()], 140, 0.45),
        mark(profile["rainMarkTexture"], [*dry_contact, rainy], 20, 0.24),
        splash([*moving, absent("blockmaterial_water"), rainy,
                visible("speed", 12.0, 65535.0)]),
        splash([visible("blockmaterial_water"), visible("speed", 5.0, 65535.0)]),
    ])
    return particles


def generate(path, profile):
    source = path.read_text(encoding="utf-8")
    definition = json.loads(source)
    if definition.get("generic", {}).get("type") != "ground_wheel":
        return False

    ground = definition["ground"]
    if not ground["isWheel"] or ground["height"] <= 0 or ground["width"] <= 0:
        raise ValueError(f"{path}: expected positive road wheel dimensions")
    effects = {
        "particles": wheel_particles(ground["height"], ground["width"], profile),
        "sounds": wheel_sounds(profile, ground["width"]),
    }

    # Replace only the existing rendering arrays, preserving other formatting.
    updated = source
    for key, values in effects.items():
        if definition["rendering"][key] == values:
            continue
        matches = list(re.finditer(rf'(?m)^([ \t]*)"{key}"\s*:\s*', updated))
        if len(matches) != 1:
            raise ValueError(f"{path}: expected one rendering.{key} array")
        match = matches[0]
        start = match.end()
        _, length = json.JSONDecoder().raw_decode(updated[start:])
        indent = match.group(1)
        replacement = json.dumps(values, indent=2).replace("\n", "\n" + indent)
        updated = updated[:start] + replacement + updated[start + length:]
        definition["rendering"][key] = values
    if updated == source:
        return False
    if json.loads(updated) != definition:
        raise ValueError(f"{path}: unexpected change outside generated rendering arrays")
    path.write_text(updated, encoding="utf-8")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True, help="Pack wheel effect asset profile")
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
    profile = json.loads(args.profile.read_text(encoding="utf-8"))
    changed = sum(generate(path, profile) for path in sorted(files))
    print(f"Updated {changed} wheel definitions.")


if __name__ == "__main__":
    main()
