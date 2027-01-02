import itertools
import json
import unittest
import wave
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from tempfile import NamedTemporaryFile
from unittest.mock import patch

from jsonschema import Draft202012Validator

from file_learning.assessment import ASSESSMENT_CATALOG, assess_practice, key_route, validate_new_practice
from file_learning.github_worker import GitHub
from file_learning.records import canonical, digest
from file_learning.routing import document
from file_learning.scoring import (
    ACADEMIC_READING_RAW_TO_BAND,
    ACADEMIC_READING_TABLE_PATH,
    ACADEMIC_READING_TABLE_SHA256,
    criterion_mean,
    round_half_up,
    writing_mean,
    SPEAKING_CRITERIA,
    WRITING_TASK1_CRITERIA,
    WRITING_TASK2_CRITERIA,
    score_reading,
    score_reading_official,
    score_reading_practice,
    score_speaking,
    score_writing,
    score_writing_task,
    score_writing_component,
    score_overall,
    verify_audio_bytes,
)


def _nearest_half(value):
    return int(value * 2 + 0.5) / 2


class ScoringHarnessTests(unittest.TestCase):
    def test_reading_table_has_all_raw_edges_and_expected_bands(self):
        self.assertEqual(set(ACADEMIC_READING_RAW_TO_BAND), set(range(41)))
        self.assertEqual(score_reading_official(0)["band"], 0)
        self.assertEqual(score_reading_official(40)["band"], 9)
        expected = {1: 1, 2: 1.5, 5: 2.5, 12: 4, 13: 4.5, 22: 5.5, 26: 6,
                    29: 6.5, 32: 7, 34: 7.5, 36: 8, 38: 8.5, 39: 9}
        for raw, band in expected.items():
            self.assertEqual(score_reading_official(raw)["band"], band)

    def test_reading_practice_is_distinct_from_official_conversion(self):
        official, practice = score_reading_official(30), score_reading_practice(30)
        self.assertFalse(official["official"])
        self.assertEqual(official["score_status"], "reference_conversion")
        self.assertEqual(official["table_id"], "IELTS-ACADEMIC-READING-RAW-BAND-V1")
        self.assertIn("ielts.org", official["table_source"])
        self.assertFalse(practice["official"])
        self.assertEqual(practice["score_status"], "practice_estimate")
        self.assertEqual(official["threshold_status"], "published_average_anchors_with_internal_estimates")
        self.assertEqual(official["published_anchors"], {"15": 5.0, "23": 6.0, "30": 7.0, "35": 8.0})
        self.assertIn("exact thresholds vary", official["notice"].casefold())

    def test_all_41_rows_match_the_project_table_and_pinned_digest(self):
        table = document(ACADEMIC_READING_TABLE_PATH)
        self.assertEqual(digest(table), ACADEMIC_READING_TABLE_SHA256)
        self.assertEqual(set(table["raw_to_band"]), {str(i) for i in range(41)})
        for raw in range(41):
            converted = score_reading_practice(raw)
            self.assertEqual(converted["table_sha256"], digest(table))
            self.assertEqual(converted["table_path"], ACADEMIC_READING_TABLE_PATH)
            self.assertTrue(converted["display_only"])
            self.assertEqual(converted["band"], table["raw_to_band"][str(raw)])
            self.assertEqual(converted["row_basis"], "published_average_anchor"
                             if raw in (15, 23, 30, 35) else "internal_estimate")

    def test_reading_rejects_malformed_and_out_of_range(self):
        for raw in (-1, 41, 2.5, True, "20"):
            with self.assertRaises(ValueError):
                score_reading(raw)
        with self.assertRaises(ValueError):
            score_reading_official(20, table_id="unverified-table")
        with self.assertRaises(ValueError):
            score_reading_practice(20, table_id="unverified-table")

    def test_writing_every_integer_band_and_weighted_task_two(self):
        for band in range(10):
            t1 = {criterion: band for criterion in WRITING_TASK1_CRITERIA}
            t2 = {criterion: band for criterion in WRITING_TASK2_CRITERIA}
            result = score_writing(t1, t2)
            self.assertFalse(result["official"])
            self.assertIsNone(result["calculation"]["reported_band"])
            self.assertEqual(writing_mean(t1, t2), band)
        self.assertEqual(writing_mean({criterion: 9 for criterion in WRITING_TASK1_CRITERIA},
                                      {criterion: 6 for criterion in WRITING_TASK2_CRITERIA}), 7)

    def test_writing_half_band_rounding_and_validity_flags(self):
        values = dict(zip(WRITING_TASK2_CRITERIA, [6, 6, 7, 7]))
        self.assertEqual(criterion_mean(values, WRITING_TASK2_CRITERIA), 6.5)
        task1 = dict(zip(WRITING_TASK1_CRITERIA, [6, 6, 6, 7]))
        blocked = score_writing(task1, values, word_count_task1=149, word_count_task2=249,
                                visual_present=False)
        self.assertEqual(blocked["score_status"], "blocked")
        self.assertIsNone(blocked["calculation"]["reported_band"])
        task_boundary = score_writing(
            dict(zip(WRITING_TASK1_CRITERIA, [6, 6, 6, 7])),
            dict(zip(WRITING_TASK2_CRITERIA, [6, 6, 6, 6])),
        )
        self.assertIn("half_band_boundary", task_boundary["validity_flags"])
        self.assertIsNone(task_boundary["calculation"]["reported_band"])

    def test_all_1369_writing_sum_pairs_use_unrounded_task_means(self):
        def vector(names, total):
            return {name: max(0, min(9, total - 9 * i)) for i, name in enumerate(names)}
        for a, b in itertools.product(range(37), repeat=2):
            first, second = vector(WRITING_TASK1_CRITERIA, a), vector(WRITING_TASK2_CRITERIA, b)
            expected = (a + 2 * b) / 12
            self.assertAlmostEqual(writing_mean(first, second), expected)
            checked = score_writing(first, second, word_count_task1=150,
                                    word_count_task2=250, visual_present=True)
            self.assertIsNone(checked["score"])
            self.assertEqual("half_band_boundary" in checked["validity_flags"],
                             bool(a % 2 or b % 2 or (a + 2 * b) % 6 == 3))

    def test_writing_rejects_missing_or_bad_criteria(self):
        valid = {criterion: 6 for criterion in WRITING_TASK1_CRITERIA}
        with self.assertRaises(ValueError):
            score_writing(valid, {"task_response": 6})
        with self.assertRaises(ValueError):
            score_writing({**valid, "grammar": 10}, valid)

    def test_speaking_every_band_and_missing_audio(self):
        for band in range(10):
            result = score_speaking({criterion: band for criterion in SPEAKING_CRITERIA},
                                    audio_complete=True, audio_source_id="fixture-audio")
            self.assertIsNone(result["calculation"]["reported_band"])
            self.assertIn("candidate_audio_unverified", result["validity_flags"])
        blocked = score_speaking({criterion: 7 for criterion in SPEAKING_CRITERIA}, audio_complete=False)
        self.assertEqual(blocked["score_status"], "blocked")
        self.assertIsNone(blocked["calculation"]["reported_band"])
        blocked = score_speaking({criterion: 7 for criterion in SPEAKING_CRITERIA}, parts=("part-1",))
        self.assertIn("incomplete_parts", blocked["validity_flags"])
        with self.assertRaises(ValueError):
            score_speaking({criterion: 7 for criterion in SPEAKING_CRITERIA}, parts="part-1")

    def test_speaking_rejects_malformed_criteria(self):
        with self.assertRaises(ValueError):
            score_speaking({criterion: 6 for criterion in SPEAKING_CRITERIA[:-1]})
        with self.assertRaises(ValueError):
            score_speaking({**{criterion: 6 for criterion in SPEAKING_CRITERIA[:-1]}, "pronunciation": 10})

    def test_writing_component_requires_linked_evidence_and_blocks(self):
        criteria = {criterion: 6 for criterion in WRITING_TASK2_CRITERIA}
        blocked = score_writing_component("task_2", criteria)
        self.assertEqual(blocked["score_status"], "blocked")
        self.assertIsNone(blocked["calculation"]["reported_band"])
        spans = {criterion: [f"span-{criterion}"] for criterion in WRITING_TASK2_CRITERIA}
        result = score_writing_component("task_2", criteria, evidence_spans=spans, word_count=250)
        self.assertIn("criterion_evidence_missing", result["validity_flags"])
        spans = {c: [{"excerpt": "word", "start_offset": 0, "end_offset": 4}] for c in criteria}
        result = score_writing_component("task_2", criteria, evidence_spans=spans,
                                         response_text="word " * 250, word_count=250)
        self.assertEqual(result["validity_flags"], ["human_calibration_required"])
        self.assertIsNone(result["calculation"]["reported_band"])

    def test_overall_arithmetic_and_audio_bytes_verification(self):
        result = score_overall({skill: 6 for skill in ("listening", "reading", "writing", "speaking")})
        self.assertEqual(result["band"], 6)
        self.assertFalse(result["official"])
        audio = BytesIO()
        with wave.open(audio, "wb") as handle:
            handle.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            handle.writeframes(bytes(16000))
        data = audio.getvalue()
        with NamedTemporaryFile() as handle:
            handle.write(data)
            handle.flush()
            verified = verify_audio_bytes(handle.name, expected_sha256=sha256(data).hexdigest(), duration_seconds=1)
            with self.assertRaisesRegex(ValueError, "AUDIO_DURATION_MISMATCH"):
                verify_audio_bytes(handle.name, duration_seconds=100)
        self.assertTrue(verified["bytes_verified"])
        self.assertFalse(verified["candidate_identity_verified"])
        self.assertEqual(verified["duration_seconds"], 1.0)
        with NamedTemporaryFile() as handle:
            handle.write(b"fixture audio bytes")
            handle.flush()
            with self.assertRaisesRegex(ValueError, "PCM_WAV_REQUIRED"):
                verify_audio_bytes(handle.name, duration_seconds=1)
        self.assertEqual(verified["verification_method"], "local_file_bytes")
        with NamedTemporaryFile() as handle:
            handle.write(data)
            handle.flush()
            with self.assertRaisesRegex(ValueError, "AUDIO_SHA256_MISMATCH"):
                verify_audio_bytes(handle.name, expected_sha256="0" * 64, duration_seconds=1)

    def test_all_criterion_vectors_are_arithmetic_only_and_never_unlock_a_band(self):
        """All 30,000 vectors for Task 1, Task 2 and Speaking."""
        for criteria_names, scorer in (
            (WRITING_TASK1_CRITERIA, lambda values: score_writing_task("task_1", values)),
            (WRITING_TASK2_CRITERIA, lambda values: score_writing_task("task_2", values)),
            (SPEAKING_CRITERIA, lambda values: score_speaking(
                values, audio_complete=True, audio_source_id="fixture-audio")),
        ):
            for vector in itertools.product(range(10), repeat=4):
                values = dict(zip(criteria_names, vector))
                result = scorer(values)
                expected = sum(vector) / 4
                self.assertEqual(criterion_mean(values, criteria_names), expected)
                self.assertEqual(round_half_up(expected), _nearest_half(expected))
                self.assertEqual("half_band_boundary" in result["validity_flags"], sum(vector) % 2 == 1)
                self.assertIn("human_calibration_required", result["validity_flags"])
                self.assertEqual(result["score_status"], "blocked")
                self.assertIsNone(result["score"])
                self.assertEqual(result["criterion_scores"], {})
                self.assertIsNone(result["calculation"]["reported_band"])


class PracticeAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.task = "QSET-MOCK-AUTH-RD001"
        self.entry = ASSESSMENT_CATALOG[self.task]
        self.sources = {self.entry[k]: document(self.entry[k]) for k in ("prompt_path", "path")}
        self.sources[ACADEMIC_READING_TABLE_PATH] = document(ACADEMIC_READING_TABLE_PATH)
        self.ids = list(self.entry["question_ids"])
        self.answers = self.sources[self.entry["path"]]["answers"]
        self.reads = []
        def ref(path):
            return {"repository": "example/study", "commit": "a" * 40, "path": path,
                    "source_id": self.task, "locator": self.task}
        self.row = {"source_refs": [ref(self.entry["prompt_path"])],
                    "payload": {"skill": "reading", "task_id": self.task,
                                "rubric_ref": ref(self.entry["path"]), "score": None,
                                "score_request": "band_estimate", "submitted_scope": list(self.ids),
                                "modality": "text", "limitations": [],
                                "evidence": self.submission(33)}}

    def submission(self, correct):
        return json.dumps({q: ("  " + self.answers[q]["target_value"].swapcase() + "  "
                               if i < correct else "wrong") for i, q in enumerate(self.ids)})

    def read(self, ref):
        self.assertEqual((ref["repository"], ref["commit"]), ("example/study", "a" * 40))
        self.reads.append(ref["path"])
        return self.sources[ref["path"]]

    def test_key_route_needs_actual_answers_and_exact_catalog_even_with_a_forged_prompt(self):
        ref = self.row["source_refs"][0]
        def route(ids, answers):
            return key_route("reading", self.task, ref, ids, self.read, submitted_answers=answers)
        complete = json.loads(self.row["payload"]["evidence"])
        for invalid in (None, {}, list(complete.values()), {**complete, self.ids[0]: "   "},
                        {**complete, self.ids[0]: 0}, {**complete, "extra": "x"}):
            self.assertIsNone(route(self.ids, invalid))
        self.assertEqual(self.reads, [])
        self.assertEqual(route(self.ids, complete), self.entry["path"])
        prompt = self.sources[self.entry["prompt_path"]]
        prompt["groups"] = [{"questions": [{"question_id": self.ids[0]}]}]
        self.assertIsNone(route(self.ids[:1], {self.ids[0]: "answer"}))
        self.assertNotIn(self.entry["path"], self.reads)

    def test_github_adapter_reads_the_table_from_the_same_content_ancestor(self):
        # Stub only transport and repository setup. The production source and
        # content-ancestry validators must still run for each of the three files.
        store = GitHub.__new__(GitHub)
        store.repository, store.sources, store._batch = "example/study", set(), None
        commit, head = "a" * 40, "b" * 40
        routes, reads = [], []
        def fake_api(path, *, optional=False):
            routes.append(path)
            if path == "repos/example/study/git/ref/heads/learning-content":
                return {"object": {"sha": head}}
            if path == f"repos/example/study/compare/{commit}...{head}":
                return {"status": "ahead"}
            self.assertTrue(path.startswith("repos/example/study/contents/knowledge/"))
            self.assertTrue(path.endswith("?ref=" + commit))
            return {"type": "file"}
        def read(pin, path):
            self.assertEqual(pin, commit)
            reads.append(path)
            return canonical(self.sources[path])
        store.api_json, store.read = fake_api, read
        result = assess_practice(self.row, store.read_assessment_source)
        self.assertEqual(result["conversion"]["band"], 7.5)
        self.assertEqual(reads, [self.entry["prompt_path"], self.entry["path"], ACADEMIC_READING_TABLE_PATH])
        self.assertIn(f"repos/example/study/contents/{ACADEMIC_READING_TABLE_PATH}?ref={commit}", routes)
        self.assertEqual(routes.count(f"repos/example/study/compare/{commit}...{head}"), 3)
        with patch.object(store, "api_json", return_value={"status": "diverged"}):
            self.assertIsNone(assess_practice(self.row, store.read_assessment_source)["score"])

    def test_all_raw_scores_are_recomputed_and_only_raw_can_be_saved(self):
        for raw in range(41):
            row = deepcopy(self.row)
            p = row["payload"]
            p["evidence"] = self.submission(raw)
            result = assess_practice(row, self.read)
            self.assertIsNone(p["score"])
            self.assertEqual(result["score_status"], "objective_practice")
            self.assertEqual(result["score"], {"type": "objective_practice", "value": raw,
                                                "maximum": 40, "provenance": "pinned_answer_key"})
            self.assertEqual(result["conversion"]["raw_score"], raw)
            self.assertEqual(result["conversion"]["band"], ACADEMIC_READING_RAW_TO_BAND[raw])
            p["score"] = result["score"]
            validate_new_practice(row, self.read)
            for tamper in ({"maximum": 9}, {"type": "model_estimated"},
                           {"value": (raw + 1) % 41}, {"provenance": "official"}):
                p["score"] = {**result["score"], **tamper}
                with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
                    validate_new_practice(row, self.read)

    def test_rejection_precedes_any_answer_key_read(self):
        for change in ({"evidence": "{}"}, {"evidence": self.submission(40)[:-1] + ',"other":"x"}'},
                       {"evidence": json.dumps({q: " " for q in self.ids})},
                       {"evidence": self.submission(40)[:-1] + ',"' + self.ids[0] + '":"duplicate"}'},
                       {"modality": "audio"}, {"score_request": "qualitative"},
                       {"limitations": ["assisted"]}, {"submitted_scope": self.ids[:39]},
                       {"submitted_scope": self.ids[:39] + [self.ids[0]]},
                       {"rubric_ref": {**self.row["payload"]["rubric_ref"], "commit": "b" * 40}}):
            row = deepcopy(self.row)
            row["payload"].update(change)
            result = assess_practice(row, self.read)
            self.assertEqual(result["score_status"], "blocked")
            self.assertIsNone(result["score"])
            self.assertIsNone(result["conversion"])
            self.assertTrue(result["missing_requirements"])
            self.assertNotIn(self.entry["path"], self.reads)
        self.sources[self.entry["prompt_path"]]["module"] = "general_training"
        self.assertIsNone(assess_practice(self.row, self.read)["score"])
        self.assertNotIn(self.entry["path"], self.reads)

    def test_raw_survives_missing_display_permission_or_unavailable_conversion(self):
        p = self.row["payload"]
        del p["score_request"]
        raw_only = assess_practice(self.row, self.read)
        self.assertEqual(raw_only["score"]["value"], 33)
        self.assertIsNone(raw_only["conversion"])
        self.assertEqual(self.reads, [self.entry["prompt_path"], self.entry["path"]])
        p["score_request"] = "band_estimate"
        self.reads.clear()
        stale = deepcopy(self.sources[ACADEMIC_READING_TABLE_PATH])
        stale["raw_to_band"]["33"] = 9.0
        for bad_table in (None, stale):
            with patch.dict(self.sources, {ACADEMIC_READING_TABLE_PATH: bad_table}):
                result = assess_practice(self.row, self.read)
                self.assertEqual(result["score"], raw_only["score"])
                self.assertIsNone(result["conversion"])
                self.assertIn("conversion_table_unavailable", result["validity_flags"])
        self.assertEqual(self.reads[:3], [self.entry["prompt_path"], self.entry["path"],
                                         ACADEMIC_READING_TABLE_PATH])
        with patch("file_learning.scoring.ACADEMIC_READING_TABLE_SHA256", "0" * 64):
            result = assess_practice(self.row, self.read)
            self.assertEqual(result["score"], raw_only["score"])
            self.assertIsNone(result["conversion"])
            self.assertIn("conversion_table_unavailable", result["validity_flags"])
        self.sources[self.entry["path"]]["band_conversion_authorized"] = False
        result = assess_practice(self.row, self.read)
        self.assertEqual(result["score"], raw_only["score"])
        self.assertIsNone(result["conversion"])
        self.assertIn("conversion_not_authorized", result["validity_flags"])

    def test_schema_rejects_numeric_blocked_results_and_mislabelled_conversions(self):
        schema = document("file_learning/schemas/v1/ielts-scoring-result.schema.json")
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        raw = assess_practice(self.row, self.read)
        blocked = score_speaking({c: 9 for c in SPEAKING_CRITERIA})
        writing = score_writing_task("task_2", {c: 7 for c in WRITING_TASK2_CRITERIA})
        for good in (raw, raw["conversion"], blocked, writing,
                     score_overall(dict.fromkeys(("reading", "writing", "speaking", "listening"), 7))):
            validator.validate(good)
        for tamper in ({"score": raw["score"]}, {"score_status": "practice_estimate"},
                       {"criterion_scores": {"grammar": 8}}, {"band": 8},
                       {"calculation": {**blocked["calculation"], "reported_band": 7}},
                       {"missing_requirements": []}, {"human_review_required": False}):
            self.assertFalse(validator.is_valid({**blocked, **tamper}))
        for tamper in ({"display_only": False}, {"official": True}, {"table_sha256": "0" * 64},
                       {"table_id": "other"}):
            self.assertFalse(validator.is_valid({**raw["conversion"], **tamper}))


if __name__ == "__main__":
    unittest.main()
