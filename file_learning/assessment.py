"""Assessment scope and new-score provenance checks (no state migration)."""
import re
from hashlib import sha256
from math import isclose, isfinite
from pathlib import Path

from file_learning import scoring
from file_learning.records import parse_object

ROOT = Path(__file__).resolve().parents[1]
ASSESSMENT_CATALOG = parse_object((ROOT / "agent-runtime/assessment.json").read_bytes(), max_bytes=128 * 1024)
LISTENING = "library/private/staging/normalized/listening_materials/"


def binding(skill, task):
    if not isinstance(task, str):
        return None
    if skill == "reading":
        entry = ASSESSMENT_CATALOG.get(task)
        if not isinstance(entry, dict):
            return None
        prompt_path, key_path = entry.get("prompt_path"), entry.get("path")
        if isinstance(prompt_path, str) and isinstance(key_path, str):
            return prompt_path, key_path
        return None
    if skill == "listening" and isinstance(task, str) and re.fullmatch(r"TEST-IELTS-VOL[0-9]{2}-[0-9]{2}-LIS", task):
        return (f"{LISTENING}learner_tests/{task}.json",
                f"{LISTENING}answer_keys/{task}_key.json")
    return None


def matched_scope(skill, task, prompt, submitted):
    """Read only a pinned prompt; submitted IDs cannot define the eligible universe."""
    try:
        if skill == "reading":
            if prompt["skill"] != "reading" or prompt["question_set_id"] != task:
                return False
            questions = [q for group in prompt["groups"] for q in group["questions"]]
        elif skill == "listening":
            if prompt["test_id"] != task or prompt["material_role"] != "learner_test_only":
                return False
            questions = [q for sec in prompt["sections"] for q in sec["questions"]]
        else:
            return False
        ids = [q["question_id"] for q in questions]
        if skill == "reading" and ids != ASSESSMENT_CATALOG[task]["question_ids"]:
            return False
        return bool(ids) and len(ids) == len(set(ids)) == len(submitted) and set(ids) == set(submitted)
    except (KeyError, TypeError, ValueError):
        return False


def prompt_bound(skill, task, ref):
    paths = binding(skill, task)
    return bool(paths and isinstance(ref, dict) and ref.get("path") == paths[0]
                and ref.get("source_id") == task
                and isinstance(ref.get("commit"), str) and re.fullmatch(r"[0-9a-f]{40}", ref["commit"])
                and isinstance(ref.get("repository"), str) and re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", ref["repository"]))


def _complete_answers(submitted, answers):
    return (isinstance(submitted, (list, tuple)) and bool(submitted)
            and all(isinstance(q, str) and q.strip() for q in submitted)
            and isinstance(answers, dict) and len(answers) == len(submitted)
            and set(answers) == set(submitted)
            and all(isinstance(value, str) and value.strip() for value in answers.values()))


def key_route(skill, task, ref, submitted, read_prompt, *, submitted_answers=None):
    """Never disclose a key for identifiers alone, blanks or a prompt-defined subset."""
    if (not prompt_bound(skill, task, ref) or not callable(read_prompt)
            or not _complete_answers(submitted, submitted_answers)):
        return None
    try:
        prompt = read_prompt(ref)
        if matched_scope(skill, task, prompt, submitted):
            return binding(skill, task)[1]
    except (ValueError, KeyError, TypeError, OSError):
        pass
    return None


PRODUCTIVE_RUBRICS = {
    "writing": "knowledge/writing/rubrics/writing-scoring-rubric.md",
    "speaking": "knowledge/speaking/rubrics/speaking-scoring-rubric.md",
}
PRODUCTIVE_RUBRIC_IDS = scoring.RUBRIC_IDS
PRODUCTIVE_DESCRIPTOR_VERSIONS = scoring.DESCRIPTOR_VERSIONS
PRODUCTIVE_SCORER_VERSIONS = scoring.SCORER_VERSIONS
PRODUCTIVE_CALIBRATION_SETS = {
    "writing": "IELTS-DESCRIPTOR-WRITING-CALIBRATION-V1",
    "speaking": "IELTS-DESCRIPTOR-SPEAKING-CALIBRATION-V1",
}
PRODUCTIVE_EVIDENCE_SCHEMA = "ielts-descriptor-estimate-v1"
PRODUCTIVE_CALIBRATION_PATH = "knowledge/assessment/ielts-descriptor-calibration-v1.json"
PRODUCTIVE_CALIBRATION_ID = "IELTS-DESCRIPTOR-CALIBRATION-V1"
PRODUCTIVE_FIXTURE_PATH = "knowledge/assessment/ielts-descriptor-calibration-fixtures-v1.json"
PRODUCTIVE_FIXTURE_ID = "IELTS-DESCRIPTOR-REGRESSION-FIXTURES-V1"


def _productive_prompt_bound(skill, task, ref):
    """Validate the local prompt identity without opening an unrelated source."""
    if not isinstance(task, str) or not isinstance(ref, dict):
        return False
    if skill not in PRODUCTIVE_RUBRICS:
        return False
    if skill == "writing" and not re.fullmatch(r"WR-[A-Za-z0-9-]+", task):
        return False
    if skill == "speaking" and not re.fullmatch(r"SP-[A-Za-z0-9-]+", task):
        return False
    expected_path = f"knowledge/{skill}/tasks/{task}.json"
    return (ref.get("path") == expected_path and ref.get("source_id") == task
            and isinstance(ref.get("commit"), str)
            and re.fullmatch(r"[0-9a-f]{40}", ref["commit"])
            and isinstance(ref.get("repository"), str)
            and re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", ref["repository"]))


def _productive_criteria(skill, task):
    if skill == "speaking":
        return scoring.SPEAKING_CRITERIA
    if re.search(r"T1(?:-|$)", task):
        return scoring.WRITING_TASK1_CRITERIA
    if re.search(r"T2(?:-|$)", task):
        return scoring.WRITING_TASK2_CRITERIA
    return None


def _productive_scope_id(skill, task):
    if skill == "speaking":
        return "speaking_component"
    if re.search(r"T1(?:-|$)", task):
        return "writing_task1"
    if re.search(r"T2(?:-|$)", task):
        return "writing_task2"
    return None


def _timestamp_ms(value):
    """Accept MM:SS or MM:SS.sss, then compare with the submitted millisecond offsets."""
    match = re.fullmatch(r"([0-9]{2,}):([0-5][0-9])(?:\.([0-9]{3}))?", value)
    if not match:
        raise ValueError("UNVERIFIED_SCORE_EVIDENCE")
    minutes, seconds, fraction = match.groups()
    return (int(minutes) * 60 + int(seconds)) * 1000 + int(fraction or 0)


def _parse_productive_evidence(payload, skill, task, rubric_id, criteria, scope):
    """Check structural consistency only. This never authorizes a score."""
    try:
        envelope = parse_object(payload["evidence"].encode(), max_bytes=64 * 1024)
    except (AttributeError, TypeError, ValueError):
        raise ValueError("UNVERIFIED_SCORE_EVIDENCE") from None

    def need(ok):
        if not ok:
            raise ValueError("UNVERIFIED_SCORE_EVIDENCE")

    need(envelope.get("schema") == PRODUCTIVE_EVIDENCE_SCHEMA)
    need(envelope.get("score_status") == "practice_estimate")
    need(envelope.get("official") is False)
    need(envelope.get("module") == "academic")
    need(envelope.get("skill") == skill and envelope.get("task_id") == task)
    need(envelope.get("rubric_id") == rubric_id)
    need(envelope.get("descriptor_version") == PRODUCTIVE_DESCRIPTOR_VERSIONS[skill])
    need(envelope.get("scorer_version") == PRODUCTIVE_SCORER_VERSIONS[skill])
    need(envelope.get("calibration_set_id") == PRODUCTIVE_CALIBRATION_SETS[skill])
    need(envelope.get("calibration_status") == "internal_regression_passed")
    need(type(envelope.get("calibration_disagreements")) is int
         and envelope["calibration_disagreements"] == 0)
    envelope_scope = envelope.get("scope")
    need(isinstance(envelope_scope, list) and set(envelope_scope) == set(scope)
         and len(envelope_scope) == len(scope))
    need(envelope.get("scope_type") == _productive_scope_id(skill, task))
    need(envelope.get("scope_complete") is True)
    need(envelope.get("response_complete") is True)
    need(envelope.get("confidence") in {"medium", "high"})
    need(envelope.get("human_review_required") is False)
    need(envelope.get("copied_prompt") is not True)
    need(envelope.get("memorised_text") is not True)
    need(envelope.get("prompt_leakage") is not True)
    if skill == "writing":
        response_text = envelope.get("response_text")
        need(isinstance(response_text, str) and bool(response_text.strip()))
        need(envelope.get("response_sha256") == sha256(response_text.encode("utf-8")).hexdigest())
        need(type(envelope.get("word_count")) is int
             and envelope.get("word_count") == len(response_text.split()))
    else:
        transcript_text = envelope.get("transcript_text")
        need(isinstance(transcript_text, str) and bool(transcript_text.strip()))
        need(envelope.get("transcript_sha256") == sha256(transcript_text.encode("utf-8")).hexdigest())
        verification = envelope.get("audio_verification")
        need(isinstance(verification, dict)
             and verification.get("status") == "accessible_verified"
             and verification.get("verification_method") in {"connected_tool_bytes", "local_file_bytes"}
             and verification.get("bytes_verified") is True
             and type(verification.get("duration_seconds")) in (int, float)
             and isfinite(verification["duration_seconds"]) and verification["duration_seconds"] > 0
             and re.fullmatch(r"[0-9a-f]{64}", str(verification.get("sha256", ""))))
    need(envelope.get("flags") == [] and envelope.get("validity_flags") == [])

    scores = envelope.get("criterion_scores")
    need(isinstance(scores, dict) and set(scores) == set(criteria))
    values = []
    for criterion in criteria:
        value = scores[criterion]
        need(type(value) is int and 0 <= value <= 9)
        values.append(float(value))

    evidence = envelope.get("evidence")
    need(isinstance(evidence, list) and len(evidence) >= len(criteria))
    covered = set()
    span_ids, covered_parts = set(), set()
    for item in evidence:
        need(isinstance(item, dict) and item.get("criterion") in criteria)
        need(isinstance(item.get("rationale"), str) and bool(item["rationale"].strip()))
        need(isinstance(item.get("span_id"), str) and bool(item["span_id"].strip()))
        need(item["span_id"] not in span_ids)
        span_ids.add(item["span_id"])
        need(item.get("descriptor_band") == f"band_{scores.get(item.get('criterion'))}")
        need(isinstance(item.get("observed_feature"), str)
             and bool(item["observed_feature"].strip()))
        if skill == "writing":
            need(scoring.matches_excerpt(response_text, item))
        else:
            start, end = item.get("timestamp_start_ms"), item.get("timestamp_end_ms")
            duration_ms = int(verification["duration_seconds"] * 1000)
            need(type(start) is int and type(end) is int and 0 <= start < end <= duration_ms)
            timestamp = item.get("timestamp")
            need(isinstance(timestamp, str) and timestamp.count("-") == 1
                 and tuple(map(_timestamp_ms, timestamp.split("-"))) == (start, end))
            need(item.get("part_id") in scope)
            covered_parts.add(item["part_id"])
        covered.add(item["criterion"])
    need(covered == set(criteria))
    if skill == "speaking":
        need(covered_parts == set(scope))

    calculation = envelope.get("calculation")
    need(isinstance(calculation, dict)
         and calculation.get("formula") == "mean_four_criteria_round_half_up")
    expected = sum(values) / len(values)
    unrounded = calculation.get("unrounded_mean")
    reported = calculation.get("reported_band")
    need(type(unrounded) in (int, float) and isfinite(unrounded)
         and isclose(float(unrounded), expected, rel_tol=0, abs_tol=1e-9))
    boundary = abs(float(unrounded) * 4 - round(float(unrounded) * 4)) < 1e-9 and int(round(float(unrounded) * 4)) % 2 == 1
    need(not boundary)
    need(type(reported) in (int, float) and isfinite(reported)
         and scoring.round_half_up(expected) == reported)
    return envelope, float(reported)


def _is_training_audio(ref):
    if not isinstance(ref, dict):
        return False
    if "audio_training/" in str(ref.get("path")).casefold():
        return True
    # Recognize a renamed training file by its bundled digest as well. Unknown
    # hashes do not identify a human speaker and never authorize a score.
    checksum = ref.get("sha256")
    if not isinstance(checksum, str):
        return False
    try:
        manifest = parse_object((ROOT / "knowledge/speaking/audio_training/manifest.json").read_bytes(),
                                max_bytes=128 * 1024)
        return any(asset["sha256"] == checksum for asset in manifest["assets"])
    except (OSError, TypeError, KeyError, ValueError):
        return False


def _inspect_productive_evidence(row, read_source):
    """Inspect a legacy regression envelope, never certify ratings or candidate audio."""
    p = row["payload"]
    score = p.get("score")
    skill, task, rubric = p.get("skill"), p.get("task_id"), p.get("rubric_ref")

    def need(ok):
        if not ok:
            raise ValueError("UNVERIFIED_SCORE_EVIDENCE")

    need(skill in PRODUCTIVE_RUBRICS and isinstance(rubric, dict))
    need(isinstance(score, dict) and score.get("type") == "model_estimated"
         and score.get("provenance") == PRODUCTIVE_SCORER_VERSIONS.get(skill))
    need(score.get("maximum") == 9 and type(score.get("value")) in (int, float)
         and isfinite(score["value"]) and 0 <= score["value"] <= 9)
    need(isclose(float(score["value"]) * 2, round(float(score["value"]) * 2),
                rel_tol=0, abs_tol=1e-9))
    need(p.get("limitations") == [])
    need(p.get("score_request") == "band_estimate")
    need(p.get("modality") == ("text" if skill == "writing" else "audio"))
    need(rubric.get("path") == PRODUCTIVE_RUBRICS[skill]
         and rubric.get("source_id") == PRODUCTIVE_RUBRIC_IDS[skill]
         and rubric.get("locator") == PRODUCTIVE_RUBRIC_IDS[skill])
    criteria = _productive_criteria(skill, task)
    need(criteria is not None)
    scope = p.get("submitted_scope")
    if skill == "writing":
        need(isinstance(scope, list) and scope == [task])
    else:
        need(isinstance(scope, list) and set(scope) == {"part-1", "part-2", "part-3"}
             and len(scope) == 3)
    rubric_id = PRODUCTIVE_RUBRIC_IDS[skill]
    envelope, expected = _parse_productive_evidence(p, skill, task, rubric_id, criteria, scope)
    need(isclose(float(score["value"]), expected, rel_tol=0, abs_tol=1e-9))

    calibration = envelope.get("calibration_ref")
    need(isinstance(calibration, dict)
         and calibration.get("path") == PRODUCTIVE_CALIBRATION_PATH
         and calibration.get("source_id") == PRODUCTIVE_CALIBRATION_ID
         and calibration.get("locator") == PRODUCTIVE_CALIBRATION_ID
         and isinstance(calibration.get("commit"), str)
         and re.fullmatch(r"[0-9a-f]{40}", calibration["commit"])
         and isinstance(calibration.get("repository"), str)
         and re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", calibration["repository"])
         and calibration.get("repository") == rubric.get("repository")
         and calibration.get("commit") == rubric.get("commit"))
    calibration_sources = [s for s in row.get("source_refs", [])
                           if isinstance(s, dict)
                           and s.get("path") == PRODUCTIVE_CALIBRATION_PATH
                           and s.get("source_id") == PRODUCTIVE_CALIBRATION_ID
                           and s.get("repository") == calibration.get("repository")
                           and s.get("commit") == calibration.get("commit")]
    need(len(calibration_sources) == 1)
    calibration_doc = read_source(calibration_sources[0])
    need(isinstance(calibration_doc, dict)
         and calibration_doc.get("schema") == "ielts-descriptor-calibration-v1"
         and calibration_doc.get("calibration_id") == PRODUCTIVE_CALIBRATION_ID
         and calibration_doc.get("status") == "internal_regression_passed"
         and calibration_doc.get("official_result") is False)
    need(all(isinstance(calibration_doc.get(key), dict)
             for key in ("scorer_versions", "descriptor_versions", "rubric_ids",
                         "regression_scopes", "calibration_sets")))
    need(calibration_doc["scorer_versions"].get(skill) == PRODUCTIVE_SCORER_VERSIONS[skill]
         and calibration_doc["descriptor_versions"].get(skill) == PRODUCTIVE_DESCRIPTOR_VERSIONS[skill]
         and calibration_doc["rubric_ids"].get(skill) == rubric_id
         and isinstance(calibration_doc["regression_scopes"].get(skill), list)
         and envelope.get("scope_type") in calibration_doc["regression_scopes"][skill])
    set_record = calibration_doc["calibration_sets"].get(skill)
    need(isinstance(set_record, dict)
         and set_record.get("id") == PRODUCTIVE_CALIBRATION_SETS[skill]
         and set_record.get("status") == "internal_regression_passed"
         and set_record.get("unresolved_disagreements") == 0)
    regression = calibration_doc.get("regression_evidence")
    need(isinstance(regression, dict)
         and regression.get("status") == "internal_regression_passed"
         and set(regression.get("writing_cases", [])) == set(range(10))
         and set(regression.get("speaking_cases", [])) == set(range(10)))
    need(envelope.get("calibration_ref") == calibration_sources[0])
    fixture_sources = [s for s in row.get("source_refs", [])
                       if isinstance(s, dict)
                       and s.get("path") == PRODUCTIVE_FIXTURE_PATH
                       and s.get("source_id") == PRODUCTIVE_FIXTURE_ID
                       and s.get("repository") == rubric.get("repository")
                       and s.get("commit") == rubric.get("commit")]
    need(len(fixture_sources) == 1)
    fixture_doc = read_source(fixture_sources[0])
    need(isinstance(fixture_doc, dict)
         and fixture_doc.get("schema") == "ielts-descriptor-calibration-fixtures-v1"
         and fixture_doc.get("fixture_set_id") == PRODUCTIVE_FIXTURE_ID
         and fixture_doc.get("status") == "internal_regression_passed"
         and fixture_doc.get("official_result") is False
         and fixture_doc.get("scorer_versions", {}).get(skill) == PRODUCTIVE_SCORER_VERSIONS[skill])
    fixture_cases = fixture_doc.get("cases")
    need(isinstance(fixture_cases, list))
    skill_cases = [case for case in fixture_cases if isinstance(case, dict) and case.get("skill") == skill]
    need({case.get("expected_band") for case in skill_cases} == set(range(10)))
    case_id = envelope.get("calibration_case_id")
    need(isinstance(case_id, str) and any(case.get("case_id") == case_id for case in skill_cases))

    prompts = [s for s in row.get("source_refs", [])
               if _productive_prompt_bound(skill, task, s)
               and s["repository"] == rubric.get("repository")
               and s["commit"] == rubric.get("commit")]
    need(len(prompts) == 1)
    prompt = read_source(prompts[0])
    need(isinstance(prompt, dict) and prompt.get("skill") == skill
         and prompt.get("module") == "academic")
    if skill == "writing":
        need(prompt.get("task_id") == task
             and prompt.get("part") == ("task-1" if "T1" in task else "task-2"))
        prompt_text = prompt.get("prompt")
        response_text = envelope.get("response_text")
        need(isinstance(prompt_text, str) and prompt_text.strip())
        compact_prompt = " ".join(prompt_text.casefold().split())
        compact_response = " ".join(response_text.casefold().split())
        need(compact_prompt not in compact_response)
        minimum_words = 150 if re.search(r"T1(?:-|$)", task) else 250
        word_count = envelope.get("word_count")
        need(type(word_count) is int and word_count >= minimum_words)
        need(envelope.get("validity_flags") == [])
        if re.search(r"T1(?:-|$)", task):
            visual_keys = ("data_table", "visual", "figure", "chart", "map", "diagram")
            need(any(prompt.get(key) for key in visual_keys))
    else:
        need(prompt.get("speaking_set_id") == task and envelope.get("audio_complete") is True)
        audio_refs = [s for s in row.get("source_refs", [])
                      if isinstance(s, dict)
                      and ("audio" in str(s.get("path", "")).casefold()
                           or re.search(r"\.(?:wav|mp3|m4a|ogg)$", str(s.get("path", "")), re.I))]
        need(len(audio_refs) == 1 and envelope.get("audio_source_id") == audio_refs[0].get("source_id")
             and audio_refs[0].get("repository") == rubric["repository"]
             and audio_refs[0].get("commit") == rubric["commit"]
             and not _is_training_audio(audio_refs[0])
             and audio_refs[0].get("sha256") == envelope["audio_verification"].get("sha256"))
    return envelope


class _Blocked(ValueError):
    """Only stable, non-sensitive reason codes may be exposed to a learner."""


def _require(ok, reason):
    if not ok:
        raise _Blocked(reason)


def _objective_practice(row, read_source):
    p = row["payload"]
    skill, task, rubric = p["skill"], p["task_id"], p["rubric_ref"]
    scope = p["submitted_scope"]
    _require(p.get("score_request") in (None, "band_estimate"), "numeric_score_not_requested")
    _require(p["limitations"] == [], "unresolved_limitations")
    _require(isinstance(scope, list) and all(isinstance(q, str) and q.strip() for q in scope)
             and len(scope) == len(set(scope)) and scope, "incomplete_scope")
    if skill == "reading":
        entry = ASSESSMENT_CATALOG.get(task)
        _require(isinstance(entry, dict) and entry.get("grading_scope") == "OBJECTIVE_PRACTICE_ALLOWED"
                 and entry.get("objective_score_allowed") is True
                 and entry.get("official_result_allowed") is False
                 and entry.get("key_status") == "INTERNALLY_VERIFIED_PRACTICE"
                 and entry.get("question_count") == 40, "objective_practice_not_allowed")
        _require(p["modality"] == "text", "unsupported_modality")
        _require(len(scope) == 40 and set(entry["question_ids"]) == set(scope)
                 and len(entry["question_ids"]) == 40, "incomplete_scope")
    else:
        # Existing private audio route is independent of Academic Reading conversions.
        _require(skill == "listening" and p["modality"] in ("audio", "mixed"), "unsupported_modality")
    paths = binding(skill, task)
    _require(paths and isinstance(rubric, dict) and rubric.get("path") == paths[1]
             and rubric.get("source_id") == task, "pinned_key_required")
    prompts = [s for s in row["source_refs"] if prompt_bound(skill, task, s)]
    _require(len(prompts) == 1 and prompts[0]["repository"] == rubric.get("repository")
             and prompts[0]["commit"] == rubric.get("commit"), "pinned_prompt_required")
    # A fabricated list of submitted IDs does not demonstrate that answers were submitted.
    try:
        submission = parse_object(p["evidence"].encode(), max_bytes=16384)
    except (ValueError, TypeError, AttributeError):
        raise _Blocked("invalid_answer_map") from None
    _require(_complete_answers(scope, submission), "invalid_answer_map")
    prompt = read_source(prompts[0])
    _require(matched_scope(skill, task, prompt, scope), "prompt_scope_mismatch")
    if skill == "reading":
        questions = [q for group in prompt["groups"] for q in group["questions"]]
        _require(prompt.get("module") == "academic" and prompt.get("track") == "academic"
                 and prompt.get("question_count") == 40 and prompt.get("section_count") == 3
                 and prompt.get("duration_minutes") == 60 and prompt.get("passage_id")
                 and all(type(q["number"]) is int and q["number"] == i
                         for i, q in enumerate(questions, 1)), "invalid_academic_mock")

    # Never open the key until the exact prompt, immutable pin and answer map pass.
    key = read_source(rubric)
    if skill == "reading":
        _require(key.get("question_set_id") == task and key.get("passage_id") == prompt["passage_id"]
                 and key.get("verification_status") == "internally_verified_practice"
                 and key.get("practice_answer_authority") is True
                 and key.get("official_answer_authority") is False, "unverified_key")
        items = key.get("answers")
        _require(isinstance(items, dict) and set(items) == set(scope)
                 and all(type(items[q["question_id"]]["number"]) is int
                         and items[q["question_id"]]["number"] == q["number"] for q in questions),
                 "key_scope_mismatch")
    else:
        _require(key.get("test_id") == task and key.get("material_role") == "answer_key_and_evidence",
                 "unverified_key")
        entries = key.get("items", [])
        _require(isinstance(entries, list) and len(entries) == len(scope)
                 and all(isinstance(x, dict) for x in entries), "key_scope_mismatch")
        items = {x.get("question_id"): x for x in entries}
        _require(set(items) == set(scope) and all(x.get("answer_provenance_status") == "verified"
                 and x.get("source_key_ref") and x.get("validation_flags") == [] for x in entries),
                 "unverified_key")

    def norm(value):
        return " ".join(value.casefold().split())

    count = 0
    for q in scope:
        target, alternatives = items[q]["target_value"], items[q].get("acceptable_alternates", [])
        _require(isinstance(alternatives, list)
                 and all(isinstance(v, str) and v.strip() for v in [target, *alternatives]), "invalid_key_item")
        count += norm(submission[q]) in {norm(v) for v in [target, *alternatives]}
    score = {"type": "objective_practice", "value": count, "maximum": len(scope),
             "provenance": "pinned_answer_key"}
    supplied = p.get("score")
    if supplied is not None:
        # Old private Listening installations used their own raw-score provenance labels.
        if skill == "listening":
            score["provenance"] = supplied["provenance"]
        _require(type(supplied.get("value")) is int and type(supplied.get("maximum")) is int
                 and supplied == score, "score_mismatch")

    conversion, flags = None, []
    if skill == "reading" and p.get("score_request") == "band_estimate":
        if (key.get("band_conversion_authorized") is True
                and entry.get("band_table_id") == scoring.ACADEMIC_READING_TABLE_ID):
            try:
                table_ref = {"repository": rubric["repository"], "commit": rubric["commit"],
                             "source_id": entry["band_table_id"], "locator": entry["band_table_id"],
                             "path": scoring.ACADEMIC_READING_TABLE_PATH}
                table = read_source(table_ref)
                _require(isinstance(table, dict), "conversion_table_unavailable")
                conversion = scoring.score_reading_practice(count, table_id=entry["band_table_id"],
                                                            table_document=table)
            except (ValueError, TypeError, KeyError, OSError):
                flags.append("conversion_table_unavailable")
        else:
            flags.append("conversion_not_authorized")
    return {"schema": "ielts-practice-score-v1", "module": "academic", "skill": skill,
            "task_id": task, "scope": list(scope), "score_status": "objective_practice",
            "score": score, "official": False, "conversion": conversion,
            "validity_flags": flags, "missing_requirements": list(flags), "human_review_required": False}


_EVIDENCE_ERRORS = (KeyError, TypeError, ValueError, AttributeError, OSError, OverflowError, RecursionError)


def assess_practice(row, read_source):
    """Evaluate a practice row without modifying it. A trusted reader resolves pinned sources.

    Call with score=None for a new assessment. The save validator calls the same
    function with a proposed score. The conversion is for display only.
    """
    p = row["payload"]
    skill, task = p.get("skill"), p.get("task_id")
    if skill not in ("reading", "listening", "writing", "speaking"):
        raise ValueError("ASSESSMENT_SKILL_INVALID")
    scope = p.get("submitted_scope")
    if not isinstance(scope, list) or not all(isinstance(x, str) and x.strip() for x in scope):
        scope = []
    if skill in PRODUCTIVE_RUBRICS:
        # No human-rated set, independently approved scorer, or trusted candidate
        # audio reader is installed. Neither a fixture nor a caller's manifest can
        # turn a consistency check into authorization to estimate or save a band.
        flags = [scoring.HUMAN_CALIBRATION_REQUIRED]
        if skill == "speaking":
            if scope != ["part-1", "part-2", "part-3"]:
                flags.append("incomplete_parts")
            if p.get("modality") != "audio":
                flags.append("candidate_audio_required")
            else:
                flags.append("candidate_audio_unverified")
            refs = row.get("source_refs")
            if isinstance(refs, list) and any(_is_training_audio(ref) for ref in refs):
                flags.append("tts_training_only")
        if p.get("score") is not None:
            try:
                _inspect_productive_evidence(row, read_source)
            except _EVIDENCE_ERRORS:
                flags.append("unverified_score_evidence")
        return scoring.blocked_result(skill, flags, scope=scope, task_id=task)
    try:
        return _objective_practice(row, read_source)
    except _Blocked as exc:
        reason = str(exc)
    except _EVIDENCE_ERRORS:
        reason = "unverified_score_evidence"
    return scoring.blocked_result(skill, [reason], scope=scope, task_id=task)


def validate_new_practice(row, read_source):
    """Validate new saves and corrections only. Never regrade historical records."""
    p = row["payload"]
    score = p["score"]
    if score is None:
        return
    if score.get("type") == "official":
        # The learner supplies this record separately. The worker cannot authenticate a TRF.
        value = score.get("value")
        if (p.get("modality") == "official_result" and score.get("maximum") == 9
                and type(value) in (int, float) and 0 <= value <= 9 and (2 * value) % 1 == 0):
            return
        raise ValueError("UNVERIFIED_SCORE_EVIDENCE")
    result = assess_practice(row, read_source)
    if result["score_status"] != "objective_practice" or result["score"] != score:
        raise ValueError("UNVERIFIED_SCORE_EVIDENCE")
