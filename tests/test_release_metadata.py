import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from compile import VERSIONS
from release_metadata import COMPATIBILITY, describe_jars, write_metadata


class ReleaseMetadataTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "out"
        self.output.mkdir()
        self.config = json.loads((ROOT / "pack-utils.example.json").read_text())
        self.configure(list(VERSIONS))

    def configure(self, targets):
        self.config["minecraftVersions"] = targets
        (self.root / "pack-utils.json").write_text(json.dumps(self.config))
        for target in targets:
            (self.output / f"Trin Test-{target}-2.29.0.jar").write_bytes(b"test jar")

    def test_exact_loader_and_version_mapping(self):
        self.assertEqual(set(json.loads(COMPATIBILITY.read_text())), set(VERSIONS))
        before = {p.name: p.read_bytes() for p in self.output.glob("*.jar")}
        write_metadata(self.root)
        result = json.loads((self.output / "release-compatibility.json").read_text())
        self.assertEqual(result, [
            {"file": "Trin Test-1.12.2-2.29.0.jar", "buildTarget": "1.12.2",
             "compatibility": {"forge": ["1.12.2"]}},
            {"file": "Trin Test-1.16.5-2.29.0.jar", "buildTarget": "1.16.5",
             "compatibility": {"forge": ["1.16.5", "1.18.2", "1.19.2"]}},
            {"file": "Trin Test-1.20.1-2.29.0.jar", "buildTarget": "1.20.1",
             "compatibility": {"forge": ["1.20.1"], "neoforge": ["1.21.1", "26.1", "26.1.1", "26.1.2"]}},
        ])
        self.assertIn("| `Trin Test-1.20.1-2.29.0.jar` | neoforge | 1.21.1, 26.1, 26.1.1, 26.1.2 |",
                      (self.output / "release-compatibility.md").read_text())
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.output.glob("*.jar")})

    def test_configured_subset(self):
        for jar in self.output.glob("*.jar"):
            jar.unlink()
        self.configure(["1.16.5"])
        self.assertEqual([jar["buildTarget"] for jar in describe_jars(self.root)], ["1.16.5"])

    def test_missing_jar(self):
        (self.output / "Trin Test-1.20.1-2.29.0.jar").unlink()
        with self.assertRaisesRegex(ValueError, "exactly one JAR for 1.20.1"):
            describe_jars(self.root)

    def test_duplicate_jar(self):
        (self.output / "Trin Test-1.20.1-2.28.0.jar").touch()
        with self.assertRaisesRegex(ValueError, "exactly one JAR for 1.20.1"):
            describe_jars(self.root)

    def test_unexpected_jar(self):
        (self.output / "unexpected.jar").touch()
        with self.assertRaisesRegex(ValueError, "Unexpected JARs"):
            describe_jars(self.root)
