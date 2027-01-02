"""Legacy evidence integrity and the independent productive scoring block."""
import json
import unittest
from hashlib import sha256

from file_learning.assessment import (
    PRODUCTIVE_DESCRIPTOR_VERSIONS,
    PRODUCTIVE_EVIDENCE_SCHEMA,
    PRODUCTIVE_CALIBRATION_SETS,
    PRODUCTIVE_CALIBRATION_ID,
    PRODUCTIVE_CALIBRATION_PATH,
    PRODUCTIVE_FIXTURE_PATH,
    PRODUCTIVE_FIXTURE_ID,
    PRODUCTIVE_RUBRIC_IDS,
    PRODUCTIVE_SCORER_VERSIONS,
    _inspect_productive_evidence,
    assess_practice,
    validate_new_practice,
)
from file_learning.routing import document


REPO = "khanhpn308/just-ielts_learning"
PIN = "a" * 40


def source(path, source_id):
    return {"repository": REPO, "commit": PIN, "path": path,
            "source_id": source_id, "locator": source_id}


def envelope(skill, task, scope, criteria, values, **changes):
    body = {
        "schema": PRODUCTIVE_EVIDENCE_SCHEMA,
        "score_status": "practice_estimate",
        "official": False,
        "module": "academic",
        "skill": skill,
        "task_id": task,
        "rubric_id": PRODUCTIVE_RUBRIC_IDS[skill],
        "descriptor_version": PRODUCTIVE_DESCRIPTOR_VERSIONS[skill],
        "scorer_version": PRODUCTIVE_SCORER_VERSIONS[skill],
        "calibration_set_id": PRODUCTIVE_CALIBRATION_SETS[skill],
        "calibration_status": "internal_regression_passed",
        "calibration_disagreements": 0,
        "calibration_case_id": f"{skill}-band-{values[0]}",
        "scope_type": (
            "speaking_component" if skill == "speaking"
            else "writing_task1" if "T1" in task else "writing_task2"
        ),
        "scope": scope,
        "scope_complete": True,
        "response_complete": True,
        "confidence": "high",
        "human_review_required": False,
        "flags": [],
        "validity_flags": [],
        "criterion_scores": dict(zip(criteria, values)),
        "evidence": [],
        "calculation": {
            "formula": "mean_four_criteria_round_half_up",
            "unrounded_mean": sum(values) / len(values),
            "reported_band": sum(values) / len(values),
        },
    }
    if skill == "writing":
        count = changes.get("word_count", 300)
        response_text = " ".join(f"word{i}" for i in range(count))
        body["response_text"] = response_text
        body["response_sha256"] = sha256(response_text.encode("utf-8")).hexdigest()
        body["evidence"] = [
            {"criterion": criterion, "span_id": f"span-{criterion}",
             "excerpt": "word0 word1 word2", "start_offset": 0, "end_offset": 17,
             "descriptor_band": f"band_{value}",
             "observed_feature": f"feature observed for {criterion}",
             "rationale": f"observed {criterion}"}
            for criterion, value in zip(criteria, values)
        ]
    else:
        transcript_text = "The candidate develops the answer across all three parts with clear examples and connected ideas."
        body["transcript_text"] = transcript_text
        body["transcript_sha256"] = sha256(transcript_text.encode("utf-8")).hexdigest()
        body["audio_verification"] = {
            "status": "accessible_verified",
            "verification_method": "connected_tool_bytes",
            "bytes_verified": True,
            "duration_seconds": 180,
            "sha256": "a" * 64,
        }
        body["evidence"] = [
            {"criterion": criterion, "span_id": f"span-{criterion}",
             "timestamp": f"00:0{i}-00:0{i+1}", "timestamp_start_ms": i*1000,
             "timestamp_end_ms": (i+1)*1000, "part_id": scope[min(i, 2)],
             "descriptor_band": f"band_{value}",
             "observed_feature": f"feature observed for {criterion}",
             "rationale": f"observed {criterion}"}
            for i, (criterion, value) in enumerate(zip(criteria, values))
        ]
    body["calibration_ref"] = source(PRODUCTIVE_CALIBRATION_PATH, PRODUCTIVE_CALIBRATION_ID)
    body.update(changes)
    return json.dumps(body)


def row(skill, task, rubric_path, rubric_id, prompt_path, score, evidence,
        modality="text", submitted_scope=None, limitations=None):
    return {
        "payload": {
            "skill": skill,
            "task_id": task,
            "evidence": evidence,
            "submitted_scope": submitted_scope or [task],
            "limitations": limitations or [],
            "score_request": "band_estimate",
            "modality": modality,
            "rubric_ref": source(rubric_path, rubric_id),
            "score": {"type": "model_estimated", "value": score,
                      "maximum": 9, "provenance": PRODUCTIVE_SCORER_VERSIONS[skill]},
        },
        "source_refs": [source(prompt_path, task),
                        source(PRODUCTIVE_CALIBRATION_PATH, PRODUCTIVE_CALIBRATION_ID),
                        source(PRODUCTIVE_FIXTURE_PATH, PRODUCTIVE_FIXTURE_ID)],
    }


class DescriptorEstimateTests(unittest.TestCase):
    def read(self, ref):
        return document(ref["path"])

    def assertBlocked(self, record):
        result = assess_practice(record, self.read)
        self.assertEqual(result["score_status"], "blocked")
        self.assertIn("human_calibration_required", result["validity_flags"])
        self.assertNotIn("unverified_score_evidence", result["validity_flags"])
        self.assertTrue(result["human_review_required"])
        self.assertIsNone(result["score"])
        self.assertIsNone(result["conversion"])
        self.assertEqual(result["criterion_scores"], {})
        self.assertIsNone(result["calculation"]["reported_band"])
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            validate_new_practice(record, self.read)
        # The same response can still be recorded with no numeric result.
        qualitative = {**record, "payload": {**record["payload"], "score": None}}
        validate_new_practice(qualitative, lambda ref: self.fail("no source reads needed"))

    def test_internal_regression_fixture_covers_bands_zero_through_nine(self):
        fixture = self.read(source(PRODUCTIVE_FIXTURE_PATH, PRODUCTIVE_FIXTURE_ID))
        self.assertEqual(fixture["status"], "internal_regression_passed")
        self.assertFalse(fixture["official_result"])
        for skill in ("writing", "speaking"):
            bands = {case["expected_band"] for case in fixture["cases"] if case["skill"] == skill}
            self.assertEqual(bands, set(range(10)))

    def test_missing_response_or_audio_is_rejected(self):
        criteria = ("task_achievement", "coherence_cohesion", "lexical_resource", "grammar")
        evidence = json.loads(envelope(
            "writing", "WR-AUTH-T1-001", ["WR-AUTH-T1-001"], criteria,
            [6, 6, 6, 6], word_count=170, validity_flags=[]))
        evidence["response_complete"] = False
        record = row("writing", "WR-AUTH-T1-001",
                     "knowledge/writing/rubrics/writing-scoring-rubric.md",
                     "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
                     "knowledge/writing/tasks/WR-AUTH-T1-001.json", 6.0, json.dumps(evidence))
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)

    def test_copied_prompt_marker_and_exact_prompt_text_are_rejected(self):
        criteria = ("task_response", "coherence_cohesion", "lexical_resource", "grammar")
        evidence = json.loads(envelope(
            "writing", "WR-AUTH-T2-001", ["WR-AUTH-T2-001"], criteria,
            [6, 6, 6, 6], word_count=270, validity_flags=[]))
        evidence["copied_prompt"] = True
        record = row("writing", "WR-AUTH-T2-001",
                     "knowledge/writing/rubrics/writing-scoring-rubric.md",
                     "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
                     "knowledge/writing/tasks/WR-AUTH-T2-001.json", 6.0, json.dumps(evidence))
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)

    def test_audio_verification_method_bytes_and_source_digest_are_required(self):
        criteria = ("fluency_coherence", "lexical_resource", "grammar", "pronunciation")
        for field, value in (("verification_method", "metadata_only"),
                             ("bytes_verified", False),
                             ("sha256", "b" * 64)):
            evidence = json.loads(envelope(
                "speaking", "SP-AUTH-001", ["part-1", "part-2", "part-3"], criteria,
                [6, 6, 6, 6], audio_complete=True, audio_source_id="SP-AUTH-001-AUDIO"))
            evidence["audio_verification"][field] = value
            record = row("speaking", "SP-AUTH-001",
                         "knowledge/speaking/rubrics/speaking-scoring-rubric.md",
                         "SP-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
                         "knowledge/speaking/tasks/SP-AUTH-001.json", 6.0, json.dumps(evidence),
                         modality="audio", submitted_scope=["part-1", "part-2", "part-3"])
            record["source_refs"].append({**source("audio/SP-AUTH-001.wav", "SP-AUTH-001-AUDIO"), "sha256": "a" * 64})
            with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
                _inspect_productive_evidence(record, self.read)

        criteria = ("task_response", "coherence_cohesion", "lexical_resource", "grammar")
        evidence = json.loads(envelope(
            "writing", "WR-AUTH-T2-001", ["WR-AUTH-T2-001"], criteria,
            [6, 6, 6, 6], word_count=270, validity_flags=[]))
        prompt = self.read(source("knowledge/writing/tasks/WR-AUTH-T2-001.json", "WR-AUTH-T2-001"))["prompt"]
        evidence["response_text"] += " " + prompt
        evidence["word_count"] = len(evidence["response_text"].split())
        evidence["response_sha256"] = sha256(evidence["response_text"].encode("utf-8")).hexdigest()
        record = row("writing", "WR-AUTH-T2-001",
                     "knowledge/writing/rubrics/writing-scoring-rubric.md",
                     "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
                     "knowledge/writing/tasks/WR-AUTH-T2-001.json", 6.0, json.dumps(evidence))
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)

        criteria = ("fluency_coherence", "lexical_resource", "grammar", "pronunciation")
        evidence = json.loads(envelope(
            "speaking", "SP-AUTH-001", ["part-1", "part-2", "part-3"], criteria,
            [6, 6, 6, 6], audio_complete=True, audio_source_id="SP-AUTH-001-AUDIO"))
        evidence["audio_verification"]["status"] = "missing"
        record = row("speaking", "SP-AUTH-001",
                     "knowledge/speaking/rubrics/speaking-scoring-rubric.md",
                     "SP-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
                     "knowledge/speaking/tasks/SP-AUTH-001.json", 6.0, json.dumps(evidence),
                     modality="audio", submitted_scope=["part-1", "part-2", "part-3"])
        record["source_refs"].append({**source("audio/SP-AUTH-001.wav", "SP-AUTH-001-AUDIO"), "sha256": "a" * 64})
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)

    def test_consistent_writing_envelope_never_unlocks_learner_band(self):
        criteria = ("task_achievement", "coherence_cohesion", "lexical_resource", "grammar")
        record = row(
            "writing", "WR-AUTH-T1-001",
            "knowledge/writing/rubrics/writing-scoring-rubric.md",
            "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
            "knowledge/writing/tasks/WR-AUTH-T1-001.json", 6.0,
            envelope("writing", "WR-AUTH-T1-001", ["WR-AUTH-T1-001"], criteria,
                     [6, 6, 6, 6], word_count=170, validity_flags=[]),
        )
        self.assertTrue(_inspect_productive_evidence(record, self.read))
        self.assertBlocked(record)

    def test_consistent_speaking_envelope_and_hash_never_unlock_learner_band(self):
        criteria = ("fluency_coherence", "lexical_resource", "grammar", "pronunciation")
        record = row(
            "speaking", "SP-AUTH-001",
            "knowledge/speaking/rubrics/speaking-scoring-rubric.md",
            "SP-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
            "knowledge/speaking/tasks/SP-AUTH-001.json", 7.0,
            envelope("speaking", "SP-AUTH-001", ["part-1", "part-2", "part-3"], criteria,
                     [7, 7, 7, 7], audio_complete=True,
                     audio_source_id="SP-AUTH-001-AUDIO"),
            modality="audio", submitted_scope=["part-1", "part-2", "part-3"],
        )
        record["source_refs"].append({**source("audio/SP-AUTH-001.wav", "SP-AUTH-001-AUDIO"), "sha256": "a" * 64})
        self.assertTrue(_inspect_productive_evidence(record, self.read))
        self.assertBlocked(record)

    def test_tts_training_asset_cannot_be_candidate_audio_evidence(self):
        criteria = ("fluency_coherence", "lexical_resource", "grammar", "pronunciation")
        record = row(
            "speaking", "SP-AUTH-001",
            "knowledge/speaking/rubrics/speaking-scoring-rubric.md",
            "SP-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
            "knowledge/speaking/tasks/SP-AUTH-001.json", 7.0,
            envelope("speaking", "SP-AUTH-001", ["part-1", "part-2", "part-3"], criteria,
                     [7, 7, 7, 7], audio_complete=True,
                     audio_source_id="SP-AUTH-001-AUDIO"),
            modality="audio", submitted_scope=["part-1", "part-2", "part-3"],
        )
        record["source_refs"].append({
            **source("knowledge/speaking/audio_training/SP-AUTH-001.mp3", "SP-AUTH-001-AUDIO"),
            "sha256": "a" * 64,
        })
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)

        self.assertIn("tts_training_only", assess_practice(record, self.read)["validity_flags"])
        checksum = document("knowledge/speaking/audio_training/manifest.json")["assets"][0]["sha256"]
        record["source_refs"][-1].update(path="knowledge/speaking/audio/renamed.mp3", sha256=checksum)
        evidence = json.loads(record["payload"]["evidence"])
        evidence["audio_verification"]["sha256"] = checksum
        record["payload"]["evidence"] = json.dumps(evidence)
        self.assertIn("tts_training_only", assess_practice(record, self.read)["validity_flags"])
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)

    def test_evidence_span_must_link_to_response_text(self):
        criteria = ("task_response", "coherence_cohesion", "lexical_resource", "grammar")
        evidence = json.loads(envelope(
            "writing", "WR-AUTH-T2-001", ["WR-AUTH-T2-001"], criteria,
            [6, 6, 6, 6], word_count=270))
        evidence["evidence"][0]["excerpt"] = "invented excerpt"
        record = row("writing", "WR-AUTH-T2-001",
                     "knowledge/writing/rubrics/writing-scoring-rubric.md",
                     "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
                     "knowledge/writing/tasks/WR-AUTH-T2-001.json", 6.0,
                     json.dumps(evidence))
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)

    def test_bare_model_estimate_stays_fail_closed_before_source_reads(self):
        criteria = ("task_response", "coherence_cohesion", "lexical_resource", "grammar")
        record = row(
            "writing", "WR-AUTH-T2-001",
            "knowledge/writing/rubrics/writing-band-checklists.md",
            "WR-AUTH-T2-001",
            "knowledge/writing/tasks/WR-AUTH-T2-001.json", 6.0,
            envelope("writing", "WR-AUTH-T2-001", ["WR-AUTH-T2-001"], criteria,
                     [6, 6, 6, 6], word_count=270, validity_flags=[]),
        )
        reads = []
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            validate_new_practice(record, lambda ref: reads.append(ref) or self.read(ref))
        self.assertEqual(reads, [])

    def test_speaking_text_only_estimate_is_rejected_before_source_reads(self):
        criteria = ("fluency_coherence", "lexical_resource", "grammar", "pronunciation")
        record = row(
            "speaking", "SP-AUTH-001",
            "knowledge/speaking/rubrics/speaking-scoring-rubric.md",
            "SP-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
            "knowledge/speaking/tasks/SP-AUTH-001.json", 7.0,
            envelope("speaking", "SP-AUTH-001", ["part-1", "part-2", "part-3"], criteria,
                     [7, 7, 7, 7], audio_complete=True,
                     audio_source_id="SP-AUTH-001-AUDIO"),
            modality="text", submitted_scope=["part-1", "part-2", "part-3"],
        )
        reads = []
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            validate_new_practice(record, lambda ref: reads.append(ref) or self.read(ref))
        self.assertEqual(reads, [])

    def test_estimate_must_match_criterion_mean_and_have_complete_evidence(self):
        criteria = ("task_response", "coherence_cohesion", "lexical_resource", "grammar")
        record = row(
            "writing", "WR-AUTH-T2-001",
            "knowledge/writing/rubrics/writing-scoring-rubric.md",
            "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
            "knowledge/writing/tasks/WR-AUTH-T2-001.json", 7.0,
            envelope("writing", "WR-AUTH-T2-001", ["WR-AUTH-T2-001"], criteria,
                     [6, 6, 6, 6], word_count=270, validity_flags=[]),
        )
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)

        incomplete = row(
            "writing", "WR-AUTH-T2-001",
            "knowledge/writing/rubrics/writing-scoring-rubric.md",
            "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
            "knowledge/writing/tasks/WR-AUTH-T2-001.json", 6.0,
            envelope("writing", "WR-AUTH-T2-001", ["WR-AUTH-T2-001"], criteria,
                     [6, 6, 6, 6], word_count=270, validity_flags=[], scope_complete=False),
        )
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(incomplete, self.read)

    def test_estimate_requires_explicit_band_request(self):
        criteria = ("task_achievement", "coherence_cohesion", "lexical_resource", "grammar")
        record = row(
            "writing", "WR-AUTH-T1-001",
            "knowledge/writing/rubrics/writing-scoring-rubric.md",
            "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
            "knowledge/writing/tasks/WR-AUTH-T1-001.json", 6.0,
            envelope("writing", "WR-AUTH-T1-001", ["WR-AUTH-T1-001"], criteria,
                     [6, 6, 6, 6], word_count=170, validity_flags=[]),
        )
        record["payload"]["score_request"] = "qualitative"
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)

    def test_calibration_ref_must_share_the_rubric_commit(self):
        criteria = ("task_response", "coherence_cohesion", "lexical_resource", "grammar")
        evidence = json.loads(envelope(
            "writing", "WR-AUTH-T2-001", ["WR-AUTH-T2-001"], criteria,
            [6, 6, 6, 6], word_count=270, validity_flags=[]))
        evidence["calibration_ref"]["commit"] = "b" * 40
        record = row(
            "writing", "WR-AUTH-T2-001",
            "knowledge/writing/rubrics/writing-scoring-rubric.md",
            "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
            "knowledge/writing/tasks/WR-AUTH-T2-001.json", 6.0,
            json.dumps(evidence),
        )
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)

    def test_quarter_band_tie_needs_review_even_if_rounded_arithmetic_is_correct(self):
        criteria = ("task_response", "coherence_cohesion", "lexical_resource", "grammar")
        evidence = json.loads(envelope(
            "writing", "WR-AUTH-T2-001", ["WR-AUTH-T2-001"], criteria,
            [6, 6, 6, 7], word_count=270, validity_flags=[]))
        evidence["calculation"]["reported_band"] = 6.5
        record = row(
            "writing", "WR-AUTH-T2-001",
            "knowledge/writing/rubrics/writing-scoring-rubric.md",
            "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001",
            "knowledge/writing/tasks/WR-AUTH-T2-001.json", 6.5,
            json.dumps(evidence),
        )
        with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
            _inspect_productive_evidence(record, self.read)


    def test_manifest_metadata_cannot_self_authorize(self):
        human = document("knowledge/assessment/human-calibration-manifest-v1.json")
        self.assertEqual(human["status"], "not_started")
        self.assertEqual(human["writing"]["eligible_script_count"], 0)
        self.assertEqual(human["speaking"]["eligible_recording_count"], 0)
        self.assertFalse(human["numeric_productive_scoring_enabled"])
        manifest = document(PRODUCTIVE_CALIBRATION_PATH)
        self.assertEqual(manifest["approved_scopes"], {"writing": [], "speaking": []})
        self.assertEqual(manifest["descriptor_versions"], PRODUCTIVE_DESCRIPTOR_VERSIONS)
        self.assertFalse(manifest["numeric_productive_scoring_enabled"])
        criteria = ("task_response", "coherence_cohesion", "lexical_resource", "grammar")
        task = "WR-AUTH-T2-001"
        for band in range(10):
            record = row("writing", task, "knowledge/writing/rubrics/writing-scoring-rubric.md",
                         PRODUCTIVE_RUBRIC_IDS["writing"], f"knowledge/writing/tasks/{task}.json", band,
                         envelope("writing", task, [task], criteria, [band] * 4, word_count=270,
                                  human_calibrated=True))
            def forged(ref):
                doc = self.read(ref)
                if ref["path"] == PRODUCTIVE_CALIBRATION_PATH:
                    doc.update(human_calibration_status="human_calibrated",
                               approved_scopes=doc["regression_scopes"], numeric_productive_scoring_enabled=True)
                return doc
            self.assertTrue(_inspect_productive_evidence(record, forged))
            self.assertIsNone(assess_practice(record, forged)["score"])
            with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
                validate_new_practice(record, forged)

    def test_speaking_excerpts_are_bounded_consistent_and_cover_each_part(self):
        task = "SP-AUTH-001"
        parts = ["part-1", "part-2", "part-3"]
        criteria = ("fluency_coherence", "lexical_resource", "grammar", "pronunciation")
        for changes in ({"timestamp": "invented"}, {"timestamp": "00:01-00:02"},
                        {"timestamp": "00:00-03:01", "timestamp_end_ms": 181000},
                        {"timestamp_start_ms": True}, {"part_id": "part-2"}):
            with self.subTest(changes=changes):
                evidence = json.loads(envelope("speaking", task, parts, criteria,
                                               [7] * 4, audio_complete=True, audio_source_id="candidate"))
                evidence["evidence"][0].update(changes)
                record = row("speaking", task, "knowledge/speaking/rubrics/speaking-scoring-rubric.md",
                             PRODUCTIVE_RUBRIC_IDS["speaking"], f"knowledge/speaking/tasks/{task}.json",
                             7, json.dumps(evidence), modality="audio", submitted_scope=parts)
                record["source_refs"].append({**source("audio/response.wav", "candidate"), "sha256": "a" * 64})
                with self.assertRaisesRegex(ValueError, "UNVERIFIED_SCORE_EVIDENCE"):
                    _inspect_productive_evidence(record, self.read)


if __name__ == "__main__":
    unittest.main()
