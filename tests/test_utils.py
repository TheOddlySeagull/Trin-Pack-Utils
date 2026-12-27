import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import compile as compiler
import generate_item_models as models
import generate_specular_maps as specular
import validate_json
import vehicle_damager


class PackFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.assets = self.root / models.ASSETS
        self.assets.mkdir(parents=True)
        self.textures = self.assets / "iv_test/textures"
        self.textures.mkdir(parents=True)

    def png(self, relative, color=(153, 204, 204, 128)):
        path = self.assets / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGBA", (1, 1), color).save(path)
        return path

    def jsonfile(self, relative, content):
        path = self.assets / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content), encoding="utf-8")
        return path

    def snapshot(self):
        return {p.relative_to(self.assets).as_posix(): p.read_bytes() for p in self.assets.rglob("*") if p.is_file()}

    def test_converter_from_submodule(self):
        path = self.assets / "recipe.json"
        original = b'{"materials":["minecraft:dye:0:1","minecraft:dye:15:3"]}\r\n'
        path.write_bytes(original)
        script = ROOT / "convert_item_ids.py"
        subprocess.run([sys.executable, str(script), "--target", "1.16.5"], cwd=self.root, check=True)
        self.assertIn(b"minecraft:black_dye:0:1", path.read_bytes())
        self.assertIn(b"minecraft:white_dye:0:3", path.read_bytes())
        subprocess.run([sys.executable, str(script), "--target", "1.12.2"], cwd=self.root, check=True)
        self.assertEqual(path.read_bytes(), original)
        failed = subprocess.run([sys.executable, str(script), "--target", "1.16.5", "--base-path", "missing"], cwd=self.root, capture_output=True)
        self.assertNotEqual(failed.returncode, 0)

    def test_models_all_categories_and_exact_restore(self):
        self.png("iv_test/textures/items/vehicles/vehicle.png")
        self.png("iv_test/textures/items/parts/part.png")
        self.png("iv_test/textures/items/decors/sub/roll.PNG")
        self.png("iv_test/textures/items/root.png")
        self.png("iv_test/textures/item/existing.png")
        basic = self.jsonfile("mts/models/item/basic.json", {"parent": "minecraft:item/generated"})
        before = self.snapshot()
        self.assertEqual(models.generate_models(self.root), (5, 5))
        roll = self.assets / "mts/models/item/iv_test.roll.json"
        self.assertEqual(json.loads(roll.read_text())["textures"]["layer0"], "iv_test:item/sub/roll")
        self.assertEqual(models.move_item_pngs(self.root), (4, 4, 0))
        self.assertTrue((self.textures / "item/sub/roll.png").exists())
        self.assertEqual(models.move_item_pngs(self.root, True), (4, 4, 0))
        self.assertEqual(models.cleanup_models(self.root), 5)
        self.assertTrue(basic.exists())
        self.assertEqual(self.snapshot(), before)

    def test_collisions_do_not_overwrite(self):
        self.png("iv_test/textures/items/vehicles/same.png")
        self.png("iv_test/textures/items/parts/same.png", (0, 0, 0, 255))
        before = self.snapshot()
        with self.assertRaises(FileExistsError):
            models.generate_models(self.root)
        with self.assertRaises(FileExistsError):
            models.move_item_pngs(self.root)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / models.MOVE_MANIFEST).exists())

    def test_existing_modern_assets_are_preserved(self):
        legacy = self.png("iv_test/textures/items/parts/part.png")
        modern = self.png("iv_test/textures/item/part.png", (0, 0, 0, 255))
        before = self.snapshot()
        with self.assertRaises(FileExistsError):
            models.move_item_pngs(self.root)
        self.assertEqual(self.snapshot(), before)
        modern.unlink()
        existing = self.jsonfile("mts/models/item/iv_test.part.json", models.build_model_json("iv_test", "part"))
        before = self.snapshot()
        self.assertEqual(models.generate_models(self.root), (1, 0))
        self.assertEqual(models.cleanup_models(self.root), 0)
        self.assertTrue(existing.exists())
        self.assertTrue(legacy.exists())
        self.assertEqual(self.snapshot(), before)

    def test_cleanup_refuses_edited_generated_model(self):
        self.png("iv_test/textures/items/parts/part.png")
        models.generate_models(self.root)
        generated = self.assets / "mts/models/item/iv_test.part.json"
        generated.write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            models.cleanup_models(self.root)
        self.assertTrue(generated.exists())
        self.assertTrue((self.root / models.MODEL_MANIFEST).exists())

    def test_no_manifest_no_guess_or_delete(self):
        self.png("iv_test/textures/item/keep.png")
        self.jsonfile("mts/models/item/keep.json", {})
        before = self.snapshot()
        with self.assertRaises(FileNotFoundError):
            models.cleanup_models(self.root)
        with self.assertRaises(FileNotFoundError):
            models.move_item_pngs(self.root, True)
        self.assertEqual(self.snapshot(), before)

    def test_recover_partial_move(self):
        first = self.png("iv_test/textures/items/vehicles/one.png")
        second = self.png("iv_test/textures/items/parts/two.png")
        before = self.snapshot()
        first_dest = self.textures / "item/one.png"
        first_dest.parent.mkdir()
        path = self.root / models.MOVE_MANIFEST
        models.write_manifest(path, [
            {"source": first.relative_to(self.assets).as_posix(), "destination": first_dest.relative_to(self.assets).as_posix()},
            {"source": second.relative_to(self.assets).as_posix(), "destination": "iv_test/textures/item/two.png"}])
        first.rename(first_dest)
        self.assertEqual(models.move_item_pngs(self.root, True), (2, 1, 0))
        self.assertEqual(self.snapshot(), before)

    def test_specular_options(self):
        original = self.png("iv_test/textures/vehicles/car.png")
        self.png("iv_test/textures/vehicles/rustypatchwork.png")
        self.png("iv_test/textures/vehicles/car_n.png")
        self.png("iv_test/textures/vehicles/car_mat.png")
        self.png("iv_test/textures/items/vehicles/icon.png")
        protected = self.png("iv_test/textures/vehicles/rustypatchwork_s.png")
        orphan = self.png("iv_test/textures/vehicles/orphan_s.png")
        self.assertEqual(specular.generate(self.assets, multithreading=True, exclusions=["rustypatchwork.png"], cleanup=True), (1, 1))
        self.assertTrue(protected.exists())
        self.assertFalse(orphan.exists())
        with Image.open(original.with_name("car_s.png")) as image:
            self.assertEqual(image.getpixel((0, 0)), (255, 255, 255, 128))
        self.assertEqual(specular.generate(self.assets, exclusions=["rustypatchwork.png"]), (0, 0))
        self.assertFalse(original.with_name("car_n_s.png").exists())
        self.assertFalse(original.with_name("car_mat_s.png").exists())

    def test_validator_comments(self):
        path = self.assets / "test.json"
        path.write_text('{"url":"https://site.test/a/*literal*/b", /* comment */\n"text":"\\\"//escaped", // comment\n"n":1}', encoding="utf-8")
        self.assertTrue(validate_json.validate_file(path, True)[0])
        self.assertFalse(validate_json.validate_file(path, False)[0])
        path.write_text('{"n": NaN}', encoding="utf-8")
        self.assertFalse(validate_json.validate_file(path, True)[0])
        path.write_text('{"n":1 /* unclosed', encoding="utf-8")
        self.assertFalse(validate_json.validate_file(path, True)[0])

    def test_damage_validation_and_idempotence(self):
        path = self.jsonfile("vehicle.json", {"rendering":{"animatedObjects":[{"animations":[{"variable":"door","centerPoint":[1,2,3]}, {"variable":"door2","centerPoint":[0,None,1]}, {"variable":"damage_totaled","centerPoint":None}, {"variable":"damage_totaled","centerPoint":None}]}]}})
        self.assertTrue(vehicle_damager.add_damaged_animation(path))
        result = json.loads(path.read_text())["rendering"]["animatedObjects"][0]["animations"]
        self.assertEqual(sum(a.get("variable") == "damage_totaled" for a in result), 1)
        before = path.read_bytes()
        self.assertFalse(vehicle_damager.add_damaged_animation(path))
        self.assertEqual(path.read_bytes(), before)

    def test_explicit_config(self):
        for code, _ in compiler.VERSIONS.values():
            (self.root / f"mcinterfaceforge{code}").mkdir()
        with self.assertRaises(FileNotFoundError):
            compiler.read_config(self.root)
        settings = json.loads((ROOT / "pack-utils.example.json").read_text())
        settings["minecraftVersions"] = ["1.12.2"]
        config = self.root / "pack-utils.json"
        config.write_text(json.dumps(settings))
        self.assertEqual(compiler.read_config(self.root), settings)
        self.assertEqual(compiler.select_versions(self.root, settings), ["1.12.2"])
        with self.assertRaises(ValueError):
            compiler.select_versions(self.root, settings, ["1.16.5"])
        del settings["utilities"]["convertItemIds"]
        config.write_text(json.dumps(settings))
        with self.assertRaises(ValueError):
            compiler.read_config(self.root)

    def test_obsolete_cli_not_accepted(self):
        for script, args in (
            ("convert_item_ids.py", []),
            ("convert_item_ids.py", ["--reverse"]),
            ("compile.py", ["--skip-1165"]),
            ("generate_item_models.py", ["--mode", "generate-json"]),
            ("vehicle_damager.py", ["--folder_path", str(self.assets)]),
            ("generate_specular_maps.py", ["--base-path", str(self.assets)]),
        ):
            with self.subTest(script=script, args=args):
                result = subprocess.run([sys.executable, str(ROOT / script), *args],
                                        cwd=self.root, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
        
    def test_build_success_and_failure_restore(self):
        for code, _ in compiler.VERSIONS.values():
            (self.root / f"mcinterfaceforge{code}").mkdir()
        (self.root / ("gradlew.bat" if sys.platform == "win32" else "gradlew")).touch()
        material = self.assets / "recipes.json"
        material.write_bytes(b'{"materials":["minecraft:dye:0:1","minecraft:red_dye:0:2"]}\r\n')
        self.png("iv_test/textures/items/decors/roll.png")
        self.jsonfile("mts/models/item/basic.json", {"parent":"minecraft:item/generated"})
        before = self.snapshot()
        calls = []
        def fake_gradle(root, version, *_):
            calls.append(version)
            if version == "1.12.2":
                self.assertIn(b"minecraft:dye:1:2", material.read_bytes())
            else:
                self.assertIn(b"minecraft:black_dye:0:1", material.read_bytes())
            if version == "1.20.1":
                self.assertTrue((self.textures / "item/roll.png").exists())
                self.assertTrue((self.assets / "mts/models/item/iv_test.roll.json").exists())
        settings = json.loads((ROOT / "pack-utils.example.json").read_text())
        versions = compiler.select_versions(self.root, settings)
        with patch.object(compiler, "gradle_exec", side_effect=fake_gradle):
            compiler.build(self.root, versions, settings)
        self.assertEqual(calls, list(compiler.VERSIONS))
        self.assertEqual(self.snapshot(), before)
        def fail(root, version, *args):
            fake_gradle(root, version, *args)
            if version == "1.20.1":
                raise subprocess.CalledProcessError(1, "gradle")
        with patch.object(compiler, "gradle_exec", side_effect=fail):
            with self.assertRaises(subprocess.CalledProcessError):
                compiler.build(self.root, versions, settings)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / models.MOVE_MANIFEST).exists())
        self.assertFalse((self.root / models.MODEL_MANIFEST).exists())


if __name__ == "__main__":
    unittest.main()
