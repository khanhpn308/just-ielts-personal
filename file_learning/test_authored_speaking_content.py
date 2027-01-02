"""Regression checks for authored Speaking sets and training-only TTS assets."""

import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEAKING = ROOT / "knowledge" / "speaking"


class AuthoredSpeakingContentTests(unittest.TestCase):
    def test_all_sets_have_three_part_format_metadata(self):
        tasks = sorted((SPEAKING / "tasks").glob("SP-AUTH-*.json"))
        self.assertEqual(len(tasks), 10)
        for path in tasks:
            item = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(item["module"], "academic")
            self.assertEqual(item["publication_permission"], "authorized_original")
            self.assertIn("part_1", item)
            self.assertIn("part_2", item)
            self.assertIn("part_3", item)
            self.assertEqual(item["part_2"]["prep_minutes"], 1)
            self.assertEqual(item["part_2"]["speaking_minutes"], 2)
            self.assertFalse(item["tts_training"]["pronunciation_scoring_allowed"])

    def test_tts_manifest_is_training_only_and_hashes_match(self):
        manifest = json.loads((SPEAKING / "audio_training" / "manifest.json").read_text(encoding="utf-8"))
        self.assertFalse(manifest["official_result"])
        self.assertFalse(manifest["pronunciation_scoring_allowed"])
        self.assertEqual(len(manifest["assets"]), 10)
        for asset in manifest["assets"]:
            path = ROOT / asset["path"]
            raw = path.read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), asset["sha256"])
            self.assertEqual(asset["asset_role"], "training_only")
            self.assertFalse(asset["pronunciation_scoring_allowed"])


if __name__ == "__main__":
    unittest.main()
