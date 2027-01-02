"""Quantitative IELTS Academic scoring harness.

Use assessment.assess_practice for learner submissions. Arithmetic on supplied
ratings is available separately for regression and cannot issue a productive
score. This release contains no independently calibrated productive scorer.
"""
from __future__ import annotations

import wave
from hashlib import sha256
from io import BytesIO
from math import isfinite
from numbers import Integral
from pathlib import Path
from typing import Mapping

from file_learning.records import digest, parse_object

ACADEMIC_READING_TABLE_ID = "IELTS-ACADEMIC-READING-RAW-BAND-V1"
ROOT = Path(__file__).resolve().parents[1]
ACADEMIC_READING_TABLE_PATH = "knowledge/assessment/ielts-academic-reading-raw-band-v1.json"
ACADEMIC_READING_TABLE_SHA256 = "9b0943fbc386ac54e637df389cd5e5362a759e54a4d05dc80badd5f37a69a4e8"
ACADEMIC_READING_TABLE_SOURCE = "https://ielts.org/take-a-test/your-results/ielts-scoring-in-detail"
# The other rows are local estimates, including those outside the published range.
ACADEMIC_READING_PUBLISHED_ANCHORS = {15: 5.0, 23: 6.0, 30: 7.0, 35: 8.0}
ACADEMIC_READING_THRESHOLD_STATUS = "published_average_anchors_with_internal_estimates"
ACADEMIC_READING_RAW_TO_BAND = {
    0: 0.0, 1: 1.0, 2: 1.5, 3: 2.0, 4: 2.5, 5: 2.5,
    6: 3.0, 7: 3.0, 8: 3.5, 9: 3.5, 10: 4.0, 11: 4.0,
    12: 4.0, 13: 4.5, 14: 4.5, 15: 5.0, 16: 5.0, 17: 5.0,
    18: 5.0, 19: 5.5, 20: 5.5, 21: 5.5, 22: 5.5, 23: 6.0,
    24: 6.0, 25: 6.0, 26: 6.0, 27: 6.5, 28: 6.5, 29: 6.5,
    30: 7.0, 31: 7.0, 32: 7.0, 33: 7.5, 34: 7.5, 35: 8.0,
    36: 8.0, 37: 8.5, 38: 8.5, 39: 9.0, 40: 9.0,
}
WRITING_TASK1_CRITERIA = ("task_achievement", "coherence_cohesion", "lexical_resource", "grammar")
WRITING_TASK2_CRITERIA = ("task_response", "coherence_cohesion", "lexical_resource", "grammar")
SPEAKING_CRITERIA = ("fluency_coherence", "lexical_resource", "grammar", "pronunciation")
SCORER_VERSIONS = {"writing": "JUST-IELTS-WRITING-DESCRIPTOR-SCORER-V1", "speaking": "JUST-IELTS-SPEAKING-DESCRIPTOR-SCORER-V1"}
DESCRIPTOR_VERSIONS = {"writing": "IELTS-WRITING-DESCRIPTORS-2023", "speaking": "IELTS-SPEAKING-DESCRIPTORS-PUBLIC-SNAPSHOT-V1"}
RUBRIC_IDS = {"writing": "WR-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001", "speaking": "SP-RUBRIC-IELTS-ACADEMIC-DESCRIPTOR-001"}

# No prose-to-band lookup. The paraphrases in ielts-academic-criteria-v1.json
# are for navigation only and do not assign criterion ratings.
HUMAN_CALIBRATION_REQUIRED = "human_calibration_required"


def round_half_up(value: float) -> float:
    if type(value) not in (int, float) or not 0 <= value <= 9:
        raise ValueError("BAND_VALUE_INVALID")
    return int(value * 2 + 0.5) / 2


def verify_audio_bytes(path: str | Path, *, expected_sha256: str | None = None,
                       duration_seconds: float | None = None) -> dict:
    """Inspect actual local PCM WAV frames. This cannot identify the speaker.

    The optional caller duration is checked against the decoded frame count.
    A receipt is technical metadata only. Even a valid TTS recording can have one.
    """
    if not isinstance(path, (str, Path)):
        raise ValueError("AUDIO_PATH_INVALID")
    try:
        data = Path(path).read_bytes()
    except (OSError, ValueError):
        raise ValueError("AUDIO_BYTES_UNAVAILABLE") from None
    if not data:
        raise ValueError("AUDIO_BYTES_EMPTY")
    checksum = sha256(data).hexdigest()
    if expected_sha256 is not None and checksum != expected_sha256:
        raise ValueError("AUDIO_SHA256_MISMATCH")
    try:
        with wave.open(BytesIO(data), "rb") as wav:
            frames, rate = wav.getnframes(), wav.getframerate()
            size = frames * wav.getsampwidth() * wav.getnchannels()
            if frames <= 0 or rate <= 0 or size > len(data) or len(wav.readframes(frames)) != size:
                raise ValueError("AUDIO_FRAMES_INVALID")
            duration = frames / rate
    except (wave.Error, EOFError, ZeroDivisionError):
        raise ValueError("PCM_WAV_REQUIRED") from None
    if duration_seconds is not None and (
            type(duration_seconds) not in (int, float) or not isfinite(duration_seconds)
            or duration_seconds <= 0 or abs(duration_seconds - duration) > 0.001):
        raise ValueError("AUDIO_DURATION_MISMATCH")
    return {"status": "accessible_verified", "verification_method": "local_file_bytes",
            "bytes_verified": True, "byte_count": len(data), "sha256": checksum,
            "duration_seconds": duration, "candidate_identity_verified": False}


def blocked_result(skill: str, flags: list[str], *, scope: list[str] | None = None,
                   task_id: str | None = None) -> dict:
    """Do not leak supplied ratings, inferred band ranges or an answer key."""
    if skill not in {"writing", "speaking", "reading", "listening"}:
        raise ValueError("BLOCKED_SKILL_INVALID")
    checked = list(dict.fromkeys(_flags(flags)))
    if not checked:
        raise ValueError("BLOCKED_REASON_REQUIRED")
    result = {"schema": "ielts-practice-score-v1", "module": "academic",
              "skill": skill, "task_id": task_id, "official": False,
              "score_status": "blocked", "score": None, "conversion": None,
              "scope": list(scope or []), "criterion_scores": {}, "calculation": {
                  "formula": "unavailable_due_to_evidence", "unrounded_mean": None,
                  "reported_band": None}, "validity_flags": checked, "flags": checked,
              "missing_requirements": list(checked), "qualitative_evidence": [],
              "confidence": "low", "human_review_required": True}
    if skill in RUBRIC_IDS:
        result.update(rubric_id=RUBRIC_IDS[skill], descriptor_version=DESCRIPTOR_VERSIONS[skill],
                      scorer_version=SCORER_VERSIONS[skill])
    return result


def _boundary_flag(value: float) -> bool:
    """Flag quarter-band ties that sit exactly between reportable half bands."""
    scaled = value * 4
    return abs(scaled - round(scaled)) < 1e-9 and int(round(scaled)) % 2 == 1


def _require_raw(raw: int) -> int:
    if isinstance(raw, bool) or not isinstance(raw, Integral) or not 0 <= raw <= 40:
        raise ValueError("RAW_SCORE_OUT_OF_RANGE")
    return int(raw)


def convert_academic_reading_raw(raw: int, *, official: bool = False,
                                 table_id: str = ACADEMIC_READING_TABLE_ID,
                                 table_document: dict | None = None) -> dict:
    """Convert a complete 0–40 raw score using an explicitly selected table.

    A raw conversion cannot authenticate an IELTS Test Report Form. The
    ``official`` argument is retained for compatibility, but the result always
    records ``official: false`` and labels an explicit reference conversion.
    """
    raw = _require_raw(raw)
    if not isinstance(official, bool) or not isinstance(table_id, str) or not table_id.strip():
        raise ValueError("READING_TABLE_METADATA_INVALID")
    if table_id != ACADEMIC_READING_TABLE_ID:
        raise ValueError("UNSUPPORTED_READING_TABLE")
    # Standalone arithmetic can use the bundled table. Assessments pass the
    # document read at the prompt's own learning-content commit.
    table = (parse_object((ROOT / ACADEMIC_READING_TABLE_PATH).read_bytes(), max_bytes=16384)
             if table_document is None else table_document)
    if (digest(table) != ACADEMIC_READING_TABLE_SHA256 or table["table_id"] != table_id
            or table["raw_to_band"][str(raw)] != ACADEMIC_READING_RAW_TO_BAND[raw]):
        raise ValueError("READING_TABLE_MISMATCH")
    return {"schema": "ielts-raw-band-conversion-v1", "module": "academic", "skill": "reading",
            "score_status": "reference_conversion" if official else "practice_estimate", "official": False,
            "table_id": table_id, "table_version": table["version"], "raw_score": raw, "maximum": 40,
            "band": table["raw_to_band"][str(raw)], "display_only": True,
            "table_source": table["table_source"], "table_path": ACADEMIC_READING_TABLE_PATH,
            "table_sha256": ACADEMIC_READING_TABLE_SHA256, "table_digest_basis": "canonical_json",
            "threshold_status": table["threshold_status"],
            "published_anchors": table["published_anchors"],
            "row_basis": ("published_average_anchor" if str(raw) in table["published_anchors"]
                          else "internal_estimate"),
            "notice": table["notice"]}


def score_reading(raw: int, *, mode: str = "practice_estimate",
                  table_id: str = ACADEMIC_READING_TABLE_ID,
                  table_document: dict | None = None) -> dict:
    if mode not in {"official", "practice_estimate"}:
        raise ValueError("UNSUPPORTED_SCORE_MODE")
    return convert_academic_reading_raw(raw, official=mode == "official", table_id=table_id,
                                        table_document=table_document)


def _criterion_scores(values: Mapping[str, int], criteria: tuple[str, ...]) -> dict[str, int]:
    if not isinstance(values, Mapping) or set(values) != set(criteria):
        raise ValueError("CRITERION_SCOPE_INCOMPLETE")
    result = {}
    for criterion in criteria:
        value = values[criterion]
        if isinstance(value, bool) or not isinstance(value, Integral) or not 0 <= value <= 9:
            raise ValueError("CRITERION_SCORE_OUT_OF_RANGE")
        result[criterion] = int(value)
    return result


def criterion_mean(values: Mapping[str, int], criteria: tuple[str, ...]) -> float:
    """Arithmetic on an externally supplied four-rating vector, never an assessment."""
    if criteria not in (WRITING_TASK1_CRITERIA, WRITING_TASK2_CRITERIA, SPEAKING_CRITERIA):
        raise ValueError("CRITERION_SCOPE_INCOMPLETE")
    return sum(_criterion_scores(values, criteria).values()) / 4


def writing_mean(task1: Mapping[str, int], task2: Mapping[str, int]) -> float:
    """Combine unrounded task means for arithmetic regression only."""
    return (criterion_mean(task1, WRITING_TASK1_CRITERIA)
            + 2 * criterion_mean(task2, WRITING_TASK2_CRITERIA)) / 3


def _flags(values: list[str] | None) -> list[str]:
    if values is not None and not isinstance(values, (list, tuple)):
        raise ValueError("VALIDITY_FLAGS_INVALID")
    result = list(values or [])
    if any(not isinstance(value, str) or not value.strip() for value in result):
        raise ValueError("VALIDITY_FLAGS_INVALID")
    return result


def score_writing(task1: Mapping[str, int], task2: Mapping[str, int], *, task1_id: str | None = None,
                  task2_id: str | None = None, validity_flags: list[str] | None = None,
                  word_count_task1: int | None = None, word_count_task2: int | None = None,
                  visual_present: bool | None = None, response_complete: bool = True) -> dict:
    """Check flags without converting caller-provided ratings into a learner score."""
    t1, t2 = _criterion_scores(task1, WRITING_TASK1_CRITERIA), _criterion_scores(task2, WRITING_TASK2_CRITERIA)
    flags = _flags(validity_flags)
    if not isinstance(response_complete, bool):
        raise ValueError("RESPONSE_COMPLETE_MUST_BE_BOOLEAN")
    if not response_complete:
        flags.append("response_incomplete")
    if word_count_task1 is not None:
        if isinstance(word_count_task1, bool) or not isinstance(word_count_task1, Integral):
            raise ValueError("WORD_COUNT_INVALID")
        if word_count_task1 < 150:
            flags.append("task_1_underlength")
    if word_count_task2 is not None:
        if isinstance(word_count_task2, bool) or not isinstance(word_count_task2, Integral):
            raise ValueError("WORD_COUNT_INVALID")
        if word_count_task2 < 250:
            flags.append("task_2_underlength")
    if visual_present is not None and not isinstance(visual_present, bool):
        raise ValueError("VISUAL_PRESENCE_INVALID")
    if visual_present is False:
        flags.append("task_1_visual_missing")
    if word_count_task1 is None or word_count_task2 is None:
        flags.append("word_count_missing")
    if visual_present is None:
        flags.append("task_1_visual_missing")
    if any(_boundary_flag(value) for value in (criterion_mean(t1, WRITING_TASK1_CRITERIA),
                                               criterion_mean(t2, WRITING_TASK2_CRITERIA),
                                               writing_mean(t1, t2))):
        flags.append("half_band_boundary")
    return blocked_result("writing", flags + [HUMAN_CALIBRATION_REQUIRED],
                          scope=[x for x in (task1_id, task2_id) if x], task_id=task2_id or task1_id)


def score_writing_task(task: str, criteria: Mapping[str, int], *, task_id: str | None = None,
                       validity_flags: list[str] | None = None) -> dict:
    if task not in {"task_1", "task_2"}:
        raise ValueError("WRITING_TASK_INVALID")
    expected = WRITING_TASK1_CRITERIA if task == "task_1" else WRITING_TASK2_CRITERIA
    flags = _flags(validity_flags)
    if _boundary_flag(criterion_mean(criteria, expected)):
        flags.append("half_band_boundary")
    return blocked_result("writing", flags + [HUMAN_CALIBRATION_REQUIRED],
                          scope=[task_id or task], task_id=task_id)


def score_speaking(criteria: Mapping[str, int], *, task_id: str | None = None, audio_complete: bool = False,
                   audio_source_id: str | None = None,
                   parts: tuple[str, ...] = ("part-1", "part-2", "part-3"), validity_flags: list[str] | None = None) -> dict:
    """A complete flag and source ID cannot establish candidate audio or calibration."""
    checked = _criterion_scores(criteria, SPEAKING_CRITERIA)
    if not isinstance(audio_complete, bool):
        raise ValueError("AUDIO_COMPLETE_MUST_BE_BOOLEAN")
    flags = _flags(validity_flags)
    if isinstance(parts, str):
        raise ValueError("SPEAKING_PARTS_INVALID")
    try:
        normalized_parts = tuple(parts)
    except TypeError:
        raise ValueError("SPEAKING_PARTS_INVALID") from None
    if normalized_parts != ("part-1", "part-2", "part-3"):
        flags.append("incomplete_parts")
    if not audio_complete:
        flags.append("audio_incomplete")
    elif not isinstance(audio_source_id, str) or not audio_source_id.strip():
        flags.append("audio_source_missing")
    if _boundary_flag(criterion_mean(checked, SPEAKING_CRITERIA)):
        flags.append("half_band_boundary")
    flags.extend(["candidate_audio_unverified", HUMAN_CALIBRATION_REQUIRED])
    return blocked_result("speaking", flags, scope=list(normalized_parts), task_id=task_id)


academic_reading_raw_to_band = convert_academic_reading_raw


def score_reading_practice(raw: int, **kwargs) -> dict:
    return score_reading(raw, mode="practice_estimate", **kwargs)


def score_reading_official(raw: int, **kwargs) -> dict:
    """Explicitly select the pinned raw-to-band table conversion route."""
    return score_reading(raw, mode="official", **kwargs)


def score_writing_estimate(criteria: Mapping[str, int], *, task: str = "task_2",
                           task_id: str | None = None, validity_flags: list[str] | None = None) -> dict:
    """Convenience entry point for one Writing task's four criteria."""
    return score_writing_task(task, criteria, task_id=task_id, validity_flags=validity_flags)


def matches_excerpt(text, span):
    """Use exact Python character offsets, with an exclusive end."""
    if not isinstance(text, str) or not isinstance(span, dict):
        return False
    start, end, excerpt = span.get("start_offset"), span.get("end_offset"), span.get("excerpt")
    return (type(start) is int and type(end) is int and 0 <= start < end <= len(text)
            and isinstance(excerpt, str) and bool(excerpt.strip()) and text[start:end] == excerpt)


def score_writing_component(task: str, criteria: Mapping[str, int], *, task_id: str | None = None,
                            evidence_spans: Mapping[str, list[dict]] | None = None,
                            response_text: str | None = None, response_complete: bool = True,
                            word_count: int | None = None, visual_present: bool | None = None,
                            copied_prompt: bool = False) -> dict:
    """Diagnose evidence coverage. Span IDs alone do not establish a quotation."""
    if task not in {"task_1", "task_2"}:
        raise ValueError("WRITING_TASK_INVALID")
    expected = WRITING_TASK1_CRITERIA if task == "task_1" else WRITING_TASK2_CRITERIA
    flags = []
    if response_complete is not True or not isinstance(response_text, str) or not response_text.strip():
        flags.append("response_incomplete")
    else:
        if not isinstance(word_count, (int, type(None))) or isinstance(word_count, bool):
            raise ValueError("WORD_COUNT_INVALID")
        count = len(response_text.split())
        if word_count is not None and word_count != count:
            flags.append("word_count_mismatch")
        if count < (150 if task == "task_1" else 250):
            flags.append("underlength")
    if task == "task_1" and visual_present is not True:
        flags.append("task_1_visual_missing")
    if copied_prompt is not False:
        flags.append("copied_prompt")
    if (not isinstance(evidence_spans, Mapping) or set(evidence_spans) != set(expected)
            or not all(isinstance(spans, list) and spans
                       and all(matches_excerpt(response_text, span) for span in spans)
                       for spans in evidence_spans.values())):
        flags.append("criterion_evidence_missing")
    return score_writing_task(task, criteria, task_id=task_id, validity_flags=flags)


def score_overall(scores: Mapping[str, float], *, official: bool = False) -> dict:
    """Calculate an overall four-skill arithmetic band without authenticating it."""
    skills = ("listening", "reading", "writing", "speaking")
    if not isinstance(scores, Mapping) or set(scores) != set(skills):
        raise ValueError("OVERALL_SCOPE_INCOMPLETE")
    values = []
    for skill in skills:
        value = scores[skill]
        if (type(value) not in (int, float) or not 0 <= value <= 9
                or (2 * value) % 1 != 0):
            raise ValueError("OVERALL_BAND_OUT_OF_RANGE")
        values.append(float(value))
    mean = sum(values) / 4
    return {"schema": "ielts-overall-score-v1", "module": "academic", "skill": "overall",
            "score_status": "reference_conversion" if official else "practice_estimate", "official": False,
            "score_inputs": dict(zip(skills, values)),
            "calculation": {"formula": "mean_four_skill_bands_round_half_up", "unrounded_mean": mean,
                            "reported_band": round_half_up(mean)},
            "band": round_half_up(mean),
            "notice": "Arithmetic overall estimate is not an authenticated Test Report Form."}


def score_speaking_estimate(criteria: Mapping[str, int], **kwargs) -> dict:
    return score_speaking(criteria, **kwargs)


reading_raw_to_band = convert_academic_reading_raw
academic_reading_band = convert_academic_reading_raw
score_writing_practice = score_writing
score_speaking_practice = score_speaking
