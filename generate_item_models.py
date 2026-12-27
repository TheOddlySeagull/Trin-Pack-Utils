"""Prepare item models and PNGs for Minecraft 1.20.1, with exact restoration."""
import argparse
import hashlib
import json
from pathlib import Path

ASSETS = Path("mccore/src/main/resources/assets")
MOVE_MANIFEST = ".item_png_move_manifest.json"
MODEL_MANIFEST = ".item_model_manifest.json"


def assets_path(base_path):
    root = Path(base_path).resolve() / ASSETS
    if not root.is_dir():
        raise FileNotFoundError(f"Assets directory not found: {root}")
    return root


def read_manifest(path):
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError(f"Invalid manifest: {path}")
    return entries


def write_manifest(path, entries):
    if path.exists():
        raise FileExistsError(f"Pending operation: {path}. Restore or clean it first.")
    with path.open("x", encoding="utf-8") as file:
        json.dump(entries, file, indent=2)


def resolve_entry(root, relative):
    if not isinstance(relative, str):
        raise ValueError("Invalid manifest entry")
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Path outside assets: {relative}")
    return path


def collect_pngs(path):
    return sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() == ".png")


def item_textures(root):
    """Yield source, modern destination, and model texture ID for every item PNG."""
    for pack in sorted(root.iterdir()):
        if not pack.is_dir():
            continue
        textures = pack / "textures"
        modern = textures / "item"
        for source in collect_pngs(textures / "items"):
            relative = source.relative_to(textures / "items")
            # Drop the old classification folder (vehicles, parts, decors, ...).
            relative = Path(*relative.parts[1:]) if len(relative.parts) > 1 else relative
            destination = (modern / relative).with_suffix(".png")
            yield source, destination, pack.name
        for source in collect_pngs(modern):
            yield source, source, pack.name


def move_plan(root):
    moves = []
    destinations = set()
    for source, dest, _ in item_textures(root):
        if source == dest:
            continue
        if dest.exists() or dest in destinations:
            raise FileExistsError(f"Item texture collision: {source} -> {dest}")
        destinations.add(dest)
        moves.append((source, dest))
    return moves


def build_model_json(pack_id, texture_name):
    return {"parent": "mts:item/basic", "textures": {"layer0": f"{pack_id}:item/{texture_name}"}}


def model_plan(root):
    output = root / "mts/models/item"
    planned = {}
    count = 0
    for source, destination, pack_id in item_textures(root):
        count += 1
        relative = destination.relative_to(root / pack_id / "textures/item").with_suffix("").as_posix()
        model_path = output / f"{pack_id}.{source.stem}.json"
        data = build_model_json(pack_id, relative)
        if model_path in planned:
            raise FileExistsError(f"Duplicate item model ID: {model_path.name}")
        planned[model_path] = data
    return count, planned


def generate_models(base_path):
    base_path = Path(base_path).resolve()
    root = assets_path(base_path)
    count, planned = model_plan(root)
    new = {}
    for path, data in planned.items():
        if path.exists():
            if json.loads(path.read_text(encoding="utf-8")) != data:
                raise FileExistsError(f"Existing different item model: {path}")
        else:
            new[path] = json.dumps(data, separators=(",", ":")).encode("utf-8")
    manifest = base_path / MODEL_MANIFEST
    write_manifest(manifest, [{"path": p.relative_to(root).as_posix(), "sha256": hashlib.sha256(data).hexdigest()} for p, data in new.items()])
    try:
        for path, data in new.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as file:
                file.write(data)
    except BaseException:
        cleanup_models(base_path)
        raise
    return count, len(new)


def cleanup_models(base_path):
    base_path = Path(base_path).resolve()
    root = assets_path(base_path)
    manifest = base_path / MODEL_MANIFEST
    if not manifest.exists():
        return 0
    entries = read_manifest(manifest)
    paths = []
    for entry in entries:
        path = resolve_entry(root, entry["path"])
        if path.parent != root / "mts/models/item" or path.suffix != ".json":
            raise ValueError(f"Invalid generated model path: {path}")
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
                raise ValueError(f"Generated model was edited; refusing to remove it: {path}")
            paths.append(path)
    for path in paths:
        path.unlink()
    manifest.unlink()
    return len(paths)


def move_item_pngs(base_path, revert=False):
    base_path = Path(base_path).resolve()
    root = assets_path(base_path)
    manifest = base_path / MOVE_MANIFEST
    if revert:
        if not manifest.exists():
            raise FileNotFoundError(f"No move manifest to restore: {manifest}")
        entries = read_manifest(manifest)
        moves = []
        for entry in entries:
            source = resolve_entry(root, entry["source"])
            dest = resolve_entry(root, entry["destination"])
            source_parts, dest_parts = source.relative_to(root).parts, dest.relative_to(root).parts
            if (len(source_parts) < 4 or len(dest_parts) < 4 or source_parts[1:3] != ("textures", "items") or dest_parts[1:3] != ("textures", "item") or source_parts[0] != dest_parts[0]):
                raise ValueError(f"Invalid item move: {source} -> {dest}")
            if dest.exists() and not source.exists():
                moves.append((dest, source))
            elif source.exists() and not dest.exists():
                continue  # Not moved yet, or already restored after an interruption.
            else:
                raise ValueError(f"Cannot safely restore item texture: {source} / {dest}")
        for dest, source in moves:
            source.parent.mkdir(parents=True, exist_ok=True)
            dest.rename(source)
        manifest.unlink()
        return len(entries), len(moves), 0
    moves = move_plan(root)
    write_manifest(manifest, [{"source": s.relative_to(root).as_posix(), "destination": d.relative_to(root).as_posix()} for s, d in moves])
    try:
        for source, dest in moves:
            dest.parent.mkdir(parents=True, exist_ok=True)
            source.rename(dest)
    except BaseException:
        move_item_pngs(base_path, True)
        raise
    return len(moves), len(moves), 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-path", type=Path, default=Path.cwd(), help="Pack repository root (default: current directory)")
    parser.add_argument("--mode", choices=("generate-json", "move-png", "cleanup"), default="generate-json")
    parser.add_argument("--revert", action="store_true")
    args = parser.parse_args()
    if args.revert and args.mode != "move-png":
        parser.error("--revert requires --mode move-png")
    try:
        if args.mode == "generate-json":
            count, created = generate_models(args.base_path)
            print(f"Scanned {count} PNGs; created {created} models.")
        elif args.mode == "cleanup":
            print(f"Removed {cleanup_models(args.base_path)} generated models.")
        else:
            count, moved, _ = move_item_pngs(args.base_path, args.revert)
            print(f"Scanned {count} PNGs; moved {moved}.")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
