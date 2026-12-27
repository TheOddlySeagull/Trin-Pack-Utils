"""Convert legacy Minecraft material IDs using the shared dictionary."""
import argparse
import json
from pathlib import Path

UTILS = Path(__file__).resolve().parent
DEFAULT_DICTIONARY = UTILS / "1-12-2_1-16-5_dictionnary.json"
DEFAULT_ASSETS = Path("mccore/src/main/resources/assets")


def load_dictionary(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    replacements, filetypes = data["replacements"], data["filetypes"]
    if not isinstance(replacements, dict) or not all(isinstance(k, str) and k and isinstance(v, str) and v for k, v in replacements.items()):
        raise ValueError("Invalid replacement dictionary")
    if len(set(replacements.values())) != len(replacements):
        raise ValueError("Replacement dictionary cannot be reversed unambiguously")
    if not isinstance(filetypes, list) or not all(isinstance(s, str) and s for s in filetypes):
        raise ValueError("Invalid filetypes list")
    return replacements, filetypes


def transform(content, replacements, reverse=False):
    # Byte-level conversion preserves line endings, encoding and formatting.
    for key, value in replacements.items():
        old, new = (value, key) if reverse else (key, value)
        content = content.replace(old.encode("utf-8"), new.encode("utf-8"))
    return content


def iter_files(root, filetypes):
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"Assets directory not found: {root}")
    suffixes = {"." + ext.lower().lstrip(".") for ext in filetypes}
    return (p for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink() and p.suffix.lower() in suffixes)


def process_directory(root, replacements, filetypes, reverse=False):
    count = 0
    for path in iter_files(root, filetypes):
        original = path.read_bytes()
        updated = transform(original, replacements, reverse)
        if updated != original:
            path.write_bytes(updated)
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory_path", nargs="?", type=Path, default=DEFAULT_ASSETS)
    parser.add_argument("json_file_path", nargs="?", type=Path, default=DEFAULT_DICTIONARY)
    parser.add_argument("--reverse", action="store_true", help="Convert modern IDs to 1.12.2")
    args = parser.parse_args()
    try:
        replacements, filetypes = load_dictionary(args.json_file_path)
        count = process_directory(args.directory_path, replacements, filetypes, args.reverse)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"{'Reverse' if args.reverse else 'Forward'} conversion: {count} files changed.")


if __name__ == "__main__":
    main()
