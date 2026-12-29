import json
import tempfile
import unittest
from pathlib import Path

from generate_wheel_effects import generate, wheel_particles, LOOSE_MATERIALS


class WheelEffectsTests(unittest.TestCase):
    def test_native_particles_and_contact_position(self):
        particles = wheel_particles(1.0, 0.5)
        self.assertEqual(len(particles), 7)
        for material, particle in zip(LOOSE_MATERIALS, particles[1:-1]):
            self.assertEqual(particle["type"], "break")
            self.assertTrue(particle["getBlockPropertiesFromGround"])
            self.assertTrue(particle["useBlockColor"])
            self.assertEqual(particle["pos"], [0.0, -0.4, 0.0])
            self.assertEqual(particle["activeAnimations"][-1]["variable"],
                             f"ground_blockmaterial_{material}")
        self.assertEqual(particles[-1]["type"], "smoke")
        self.assertEqual(particles[-1]["activeAnimations"][3]["variable"],
                         "ground_skidding")
        self.assertLess(wheel_particles(0.5, 0.2)[1]["scale"], particles[1]["scale"])

    def test_only_particles_change_and_repeat_is_noop(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "wheel.json"
            original = {
                "generic": {"type": "ground_wheel"},
                "ground": {"isWheel": True, "height": 1.0, "width": 0.5},
                "rendering": {"particles": [], "sounds": [{"name": "mts:wheel_skidding"}]},
            }
            path.write_text(json.dumps(original, indent=2))
            self.assertTrue(generate(path))
            generated = json.loads(path.read_text())
            original["rendering"]["particles"] = generated["rendering"]["particles"]
            self.assertEqual(generated, original)
            first = path.read_bytes()
            self.assertFalse(generate(path))
            self.assertEqual(first, path.read_bytes())

    def test_bicycle_is_untouched(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bike.json"
            path.write_text('{"generic":{"type":"ground_wheel_bicycle"}}')
            before = path.read_bytes()
            self.assertFalse(generate(path))
            self.assertEqual(before, path.read_bytes())
