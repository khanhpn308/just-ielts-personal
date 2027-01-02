"""Regression checks for authored Academic Writing tasks and visual assets."""

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
WRITING = ROOT / "knowledge" / "writing"


class AuthoredWritingContentTests(unittest.TestCase):
    def test_all_original_tasks_have_academic_format_metadata(self):
        tasks = sorted((WRITING / "tasks").glob("WR-AUTH-*.json"))
        self.assertEqual(len(tasks), 21)
        for path in tasks:
            item = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(item["module"], "academic")
            self.assertEqual(item["publication_permission"], "authorized_original")
            self.assertEqual(item["recommended_minutes"], 20 if item["part"] == "task-1" else 40)
            self.assertEqual(item["minimum_words"], 150 if item["part"] == "task-1" else 250)
            self.assertIn("ielts.org/take-a-test/test-types/ielts-academic-test/ielts-academic-format-writing", item["format_reference_url"])

    def test_process_and_map_assets_exist_and_match_task_declarations(self):
        for task_id in ("WR-AUTH-T1-003", "WR-AUTH-T1-004", "WR-AUTH-T1-008", "WR-AUTH-T1-009"):
            item = json.loads((WRITING / "tasks" / f"{task_id}.json").read_text(encoding="utf-8"))
            visual = item.get("diagram") or item.get("map")
            self.assertIsInstance(visual, dict)
            self.assertTrue((ROOT / visual["asset_path"]).is_file())

    def test_exemplar_sets_cover_bands_six_seven_and_eight(self):
        exemplars = sorted((WRITING / "exemplars").glob("*.json"))
        self.assertGreaterEqual(len(exemplars), 2)
        for path in exemplars:
            item = json.loads(path.read_text(encoding="utf-8"))
            self.assertFalse(item["official_result"])
            self.assertEqual({sample["band"] for sample in item["band_samples"]}, {6, 7, 8})
            for sample in item["band_samples"]:
                self.assertTrue(sample["response"].strip())
                self.assertGreaterEqual(len(sample["response"].split()), 150 if "T1" in item["task_id"] else 250)
                self.assertEqual(set(sample["annotation"]), {"task_achievement", "coherence_cohesion", "lexical_resource", "grammar"} if "T1" in item["task_id"] else {"task_response", "coherence_cohesion", "lexical_resource", "grammar"})


if __name__ == "__main__":
    unittest.main()
