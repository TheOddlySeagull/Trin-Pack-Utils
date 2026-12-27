"""Add damage_totaled rotations to valid IV animated object pivots."""
import argparse
import json
import math
import random
from pathlib import Path


def valid_center(center):
    if isinstance(center, dict) and set(center) == {"x", "y", "z"}:
        coords = list(center.values())
    elif isinstance(center, list) and len(center) == 3:
        coords = center
    else:
        return False
    return all(type(c) in (int, float) and math.isfinite(c) for c in coords)


def add_damaged_animation(path, rng=None):
    rng = rng or random
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return False
    rendering = data.get("rendering")
    if not isinstance(rendering, dict):
        return False
    changed = False
    for obj in rendering.get("animatedObjects") or []:
        animations = obj.get("animations") or []
        if not isinstance(animations, list):
            continue
        valid = [a for a in animations if a.get("variable") != "damage_totaled" or valid_center(a.get("centerPoint"))]
        if len(valid) != len(animations):
            changed = True
        if not any(a.get("variable") == "damage_totaled" for a in valid):
            new = [{"animationType": "rotation", "variable": "damage_totaled", "centerPoint": a["centerPoint"],
                    "axis": [round(rng.uniform(-10, 10), 3) for _ in range(3)]}
                   for a in valid if valid_center(a.get("centerPoint"))]
            if new:
                changed = True
                valid.extend(new)
        if valid != animations:
            obj["animations"] = valid
    if changed:
        path.write_text(json.dumps(data, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder_path", "--folder-path", dest="path", type=Path, required=True)
    parser.add_argument("--seed", type=int, help="Optional seed for reproducible random rotations")
    args = parser.parse_args()
    if args.path.is_file() and args.path.suffix.lower() == ".json":
        files = [args.path]
    elif args.path.is_dir():
        files = sorted(args.path.rglob("*.json"))
    else:
        parser.error("Provide a JSON file or directory")
    rng = random.Random(args.seed)
    errors = 0
    count = 0
    for path in files:
        try:
            if add_damaged_animation(path, rng):
                count += 1
                print(f"Modified: {path}")
        except (OSError, ValueError, TypeError, AttributeError) as error:
            print(f"Error processing {path}: {error}")
            errors += 1
    print(f"Modified {count} files; {errors} errors.")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
