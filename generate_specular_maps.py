"""Generate specular maps under a pack's assets directory."""
import argparse
import fnmatch
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image

COLOR_MAP = {
    "#99CCCC": "#FFFFFF",
    "#B8B7B5": "#999999",
    "#989794": "#999999",
    "#444444": "#808080",
    "#686868": "#808080",
    "#E6E6E6": "#808080",
    "#99FFFF": "#808080",
    "#FF0000": "#808080",
    "#B70000": "#808080",
    "#874920": "#808080",
    "#CC3300": "#0C0C0C",
    "#FFCC00": "#0C0C0C",
    "#FFFFCC": "#0C0C0C",
    "#990000": "#0C0C0C",
    "#191919": "#0C0C0C",
    "#111111": "#0C0C0C",
    "#050505": "#0C0C0C",
    "#070707": "#0C0C0C",
    "#0F0F0F": "#0C0C0C",
    "#142168": "#0C0C0C",
    "#191819": "#0C0C0C",
    "#1A1A1A": "#0C0C0C",
    "#271101": "#0C0C0C",
    "#361701": "#0C0C0C",
    "#3A3A3A": "#0C0C0C",
    "#424242": "#0C0C0C",
    "#472916": "#0C0C0C",
    "#515151": "#0C0C0C",
    "#521A1C": "#0C0C0C",
    "#666666": "#0C0C0C",
    "#802625": "#0C0C0C",
    "#828282": "#0C0C0C",
    "#BFBFBF": "#0C0C0C",
    "#CCCCCC": "#0C0C0C",
    "#CEBC68": "#0C0C0C",
    "#E5E5E5": "#0C0C0C",
    "#EEE8C9": "#0C0C0C",
    "#FEF6D6": "#0C0C0C",
}
DEFAULT_COLOR = "#666666"
ASSETS = Path("mccore/src/main/resources/assets")
DEFAULT_BLACKLIST = {"vignette.png", "vingette.png"}
MAP_SUFFIXES = ("_s", "_mat", "_n", "_height")


def hex_to_rgb(color):
    return tuple(bytes.fromhex(color.lstrip("#")))


def map_pixel_color(pixel, tolerance=0):
    matches = [hex_to_rgb(value) for key, value in COLOR_MAP.items()
               if all(abs(a - b) <= tolerance for a, b in zip(pixel, hex_to_rgb(key)))]
    return min(matches, key=sum) if matches else hex_to_rgb(DEFAULT_COLOR)


def excluded(path, root, exclusions):
    relative = path.relative_to(root)
    if any(part.lower() in {"item", "items"} for part in relative.parts[:-1]):
        return True
    if path.name.lower() in DEFAULT_BLACKLIST:
        return True
    return any(fnmatch.fnmatchcase(relative.as_posix(), pattern) or fnmatch.fnmatchcase(path.name, pattern) for pattern in exclusions)


def is_source(path, root, exclusions):
    return (path.is_file() and path.suffix.lower() == ".png"
            and not path.stem.lower().endswith(MAP_SUFFIXES)
            and not excluded(path, root, exclusions))


def process_image(path, tolerance, override):
    output = path.with_name(path.stem + "_s.png")
    if output.exists() and not override:
        return False
    with Image.open(path) as source:
        image = source.convert("RGBA")
        cache = {}
        pixels = []
        data = image.get_flattened_data() if hasattr(image, "get_flattened_data") else image.getdata()
        for r, g, b, a in data:
            if not a:
                pixels.append((r, g, b, a))
                continue
            rgb = (r, g, b)
            if rgb not in cache:
                cache[rgb] = map_pixel_color(rgb, tolerance)
            pixels.append((*cache[rgb], a))
        image.putdata(pixels)
        image.save(output)
    return True


def generate(root, tolerance=0, override=False, multithreading=False, exclusions=(), cleanup=False):
    root = Path(root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Assets directory not found: {root}")
    if not 0 <= tolerance <= 255:
        raise ValueError("Noise tolerance must be between 0 and 255")
    files = sorted(path for path in root.rglob("*") if is_source(path, root, exclusions))
    def process(path):
        return process_image(path, tolerance, override)
    if multithreading:
        with ThreadPoolExecutor() as executor:
            count = sum(executor.map(process, files))
    else:
        count = sum(map(process, files))
    removed = 0
    if cleanup:
        for specular in sorted(root.rglob("*_s.png")):
            source = specular.with_name(specular.stem[:-2] + ".png")
            if excluded(source, root, exclusions) or source.stem.lower().endswith(MAP_SUFFIXES):
                continue
            if not source.exists() and not source.with_suffix(".PNG").exists():
                specular.unlink()
                removed += 1
    return count, removed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-path", type=Path, default=Path(os.environ.get("BASE_PATH", ".")), help="Pack root or assets directory")
    parser.add_argument("--noise-tolerance", type=int, default=0)
    parser.add_argument("--override-existing", action="store_true")
    parser.add_argument("--use-multithreading", action="store_true")
    parser.add_argument("--exclude", action="append", default=[], help="Exclude a filename or assets-relative glob (repeatable)")
    parser.add_argument("--cleanup-orphans", action="store_true", help="Remove orphaned specular maps in the selected assets tree")
    args = parser.parse_args()
    root = args.base_path
    if (root / ASSETS).is_dir():
        root /= ASSETS
    elif root.name != "assets" and not (root.is_dir() and any((p / "textures").is_dir() for p in root.iterdir() if p.is_dir())):
        parser.error("--base-path must point to a pack root or assets directory")
    try:
        count, removed = generate(root, args.noise_tolerance, args.override_existing, args.use_multithreading, args.exclude, args.cleanup_orphans)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"Generated {count} specular maps; removed {removed} orphaned maps.")


if __name__ == "__main__":
    main()
