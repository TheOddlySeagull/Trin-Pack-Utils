import json
import tempfile
import unittest
from pathlib import Path

from generate_wheel_effects import generate, wheel_particles, wheel_sounds, landing_sounds, LOOSE_MATERIALS


PROFILE = {
    "roadRollingSound": "example:road",
    "surfaceRollingSounds": {"dirt": "example:dirt", "sand": "example:sand"},
    "surfaceSkidSounds": {"dirt": "example:dirt_skid", "sand": "example:sand_skid"},
    "waterRollingSound": "example:water",
    "landingSounds": {
        "soft": ["example:soft"], "light": ["example:light1", "example:light2"],
        "heavy": ["example:heavy"], "severe": ["example:severe"],
    },
    "skidMarkTexture": "example:textures/skid.png",
    "rainMarkTexture": "example:textures/wet.png",
    "splashTextures": ["example:textures/splash.png"],
}


class WheelEffectsTests(unittest.TestCase):
    def test_native_particles_and_contact_position(self):
        particles = wheel_particles(1.0, 0.5, PROFILE)
        self.assertEqual(len(particles), 11)
        for material, particle in zip(LOOSE_MATERIALS, particles[1:6]):
            self.assertEqual(particle["type"], "break")
            self.assertTrue(particle["getBlockPropertiesFromGround"])
            self.assertTrue(particle["useBlockColor"])
            self.assertEqual(particle["pos"], [0.0, -0.4, 0.0])
            self.assertEqual(particle["activeAnimations"][-1]["variable"],
                             f"ground_blockmaterial_{material}")
        self.assertEqual(particles[6]["type"], "smoke")
        self.assertLess(wheel_particles(0.5, 0.2, PROFILE)[1]["scale"], particles[1]["scale"])
        self.assertEqual(particles[7]["texture"], PROFILE["skidMarkTexture"])
        self.assertEqual(particles[7]["pos"], [0.0, -0.482, 0.0])
        self.assertEqual(particles[8]["texture"], PROFILE["rainMarkTexture"])
        self.assertEqual(particles[9]["textureList"], PROFILE["splashTextures"])

    def test_sounds_are_mutually_exclusive_and_capped(self):
        sounds = {s["name"]: s for s in wheel_sounds(PROFILE, 0.5)}
        road = sounds["example:road"]
        self.assertIn({"animationType": "visibility", "variable": "ground_blockmaterial_dirt",
                       "clampMin": 0.0, "clampMax": 0.0}, road["activeAnimations"])
        self.assertIn({"animationType": "visibility", "variable": "ground_blockmaterial_dirt",
                       "clampMin": 1.0, "clampMax": 1.0},
                      sounds["example:dirt"]["activeAnimations"])
        for sound in sounds.values():
            if sound.get("looping"):
                self.assertLessEqual(sound["volumeAnimations"][0]["clampMax"], 0.24)
                self.assertNotIn("parent_soundPass", [a["variable"] for a in sound["activeAnimations"]])

    def test_landing_sounds_are_grounded_one_shots_with_covered_severities(self):
        sounds = landing_sounds(PROFILE, 0.5)
        self.assertEqual(len(sounds), 4)
        self.assertEqual(sounds[1]["soundVariations"], PROFILE["landingSounds"]["light"])
        for sound in sounds:
            self.assertFalse(sound["looping"])
            self.assertNotIn("forceSound", sound)
            self.assertIn({"animationType": "visibility", "variable": "ground_onground",
                           "clampMin": 1.0, "clampMax": 1.0}, sound["activeAnimations"])
            self.assertLessEqual(sound["volumeAnimations"][0]["clampMax"], 0.40)
        for velocity in (-0.1, -0.5, -1.5, -3.8, -4.5, -6.0, -7.5, -20.0):
            self.assertTrue(any(sound["activeAnimations"][0]["clampMin"] <= velocity <=
                                sound["activeAnimations"][0]["clampMax"] for sound in sounds))
        self.assertLess(landing_sounds(PROFILE, 0.9)[2]["pitchAnimations"][0]["offset"],
                        landing_sounds(PROFILE, 0.2)[2]["pitchAnimations"][0]["offset"])
        self.assertLess(landing_sounds(PROFILE, 0.2)[2]["volumeAnimations"][0]["clampMax"],
                        landing_sounds(PROFILE, 0.9)[2]["volumeAnimations"][0]["clampMax"])

    def test_only_effects_change_and_repeat_is_noop(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "wheel.json"
            original = {
                "generic": {"type": "ground_wheel"},
                "ground": {"isWheel": True, "height": 1.0, "width": 0.5},
                "rendering": {"particles": [], "sounds": [], "modelType": "obj"},
            }
            path.write_text(json.dumps(original, indent=2))
            self.assertTrue(generate(path, PROFILE))
            generated = json.loads(path.read_text())
            for key in ("particles", "sounds"):
                original["rendering"][key] = generated["rendering"][key]
            self.assertEqual(generated, original)
            first = path.read_bytes()
            self.assertFalse(generate(path, PROFILE))
            self.assertEqual(first, path.read_bytes())

    def test_bicycle_is_untouched(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bike.json"
            path.write_text('{"generic":{"type":"ground_wheel_bicycle"}}')
            before = path.read_bytes()
            self.assertFalse(generate(path, PROFILE))
            self.assertEqual(before, path.read_bytes())
