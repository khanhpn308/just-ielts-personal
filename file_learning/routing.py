"""Local route audit for the same exact-path contracts installed in Project."""

import re
import unicodedata
from pathlib import Path

from file_learning.records import parse_object, validate_path
from file_learning.assessment import ASSESSMENT_CATALOG, LISTENING, _complete_answers, key_route

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ("agent-runtime/core.md", "agent-runtime/router.json")


def document(path):
    return parse_object((ROOT / path).read_bytes(), max_bytes=128 * 1024)


ROUTER = document(ENTRY[1])
MATERIALS = ROUTER["materials"]
ASSESSMENT_INTENTS = frozenset(("SUBMIT_ANSWERS", "ESTIMATE_BAND", "FEEDBACK_ONLY"))


def source_branch(path):
    """Classify by namespace, independently of the read's purpose in plan()."""
    validate_path(path)
    if path.startswith(LISTENING):
        return "learning-content"
    for branch, prefixes in ROUTER["source_branches"].items():
        if any(path.startswith(p) if p.endswith("/") else path == p for p in prefixes):
            return branch
    raise ValueError("UNROUTED_SOURCE")


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def score_request(intents):
    """A request for feedback without numbers overrides a conflicting band request."""
    for intent in ("FEEDBACK_ONLY", "ESTIMATE_BAND"):
        if intent in intents:
            return ROUTER["intents"][intent]["score_request"]
    return None


def _request_line(text):
    # An essay pasted after the command line is evidence, not another instruction.
    command = normalized(text.strip().partition("\n")[0])
    return re.sub(r'''“[^”]*”|‘[^’]*’|"[^"]*"|'[^']*'|`[^`]*`''', " ", command)


def recognize(text, *, active_exercise=False):
    """Check documented phrasing. Project handles semantic paraphrases."""
    hits = []
    command = _request_line(text)
    decline = re.search(r"\b(?:không|đừng|chưa|khỏi|no|do not)\b[^,;.!?]*\bband\b", command)
    for clause in re.split(r"\s+(?:và sau đó|sau đó|và)\s+|;|[.,]\s+", command):
        clause = re.sub(r"^(?:vui lòng|làm ơn|hãy|bạn có thể|mình muốn|tôi muốn) ", "", clause.strip())
        if not clause or clause.startswith(('"', "'", "“", "‘", "`")):
            continue
        matches = [
            (len(example), intent)
            for intent, route in ROUTER["intents"].items()
            if intent != "FEEDBACK_ONLY"
            for example in route["examples"]
            if re.match(re.escape(normalized(example)) + r"(?=$|[\s?,:!.])", clause)
        ]
        # A learner may decline a conversion while still asking for the raw count.
        if any(re.search(r"(?<!\w)" + re.escape(normalized(example))
                         + r"(?!\w)(?!\s+(?:band|quy đổi)\b)", clause)
               for example in ROUTER["intents"]["FEEDBACK_ONLY"]["examples"]):
            hits.append("FEEDBACK_ONLY")
        # “Chấm bài Writing” alone requests feedback. A target band or a question
        # about the grading system never authorizes a numerical estimate.
        if (re.match(r"^(?:chấm|đánh giá|ước tính|ước lượng)\b.*\btheo band\b", clause)
                or re.match(r"^(?:chấm|đánh giá|bài|mình được|tôi được)\b.*\b(?:band (?:mấy|bao nhiêu)|bao nhiêu band)\b", clause)):
            matches.append((len(clause) + 1, "ESTIMATE_BAND"))
        if decline or re.search(r"\b(?:là gì|như thế nào|hoạt động ra sao|có nghĩa là gì)\b", clause):
            matches = [m for m in matches if m[1] != "ESTIMATE_BAND"]
        if matches:
            hits.append(max(matches)[1])
    if "FEEDBACK_ONLY" in hits:
        hits = [intent for intent in hits if intent != "ESTIMATE_BAND"]
    return tuple(dict.fromkeys(hits)) or (("SUBMIT_ANSWERS",) if active_exercise else ())


def plan_request(text, *, active_exercise=False, **context):
    """Route explicit learner selections. Only the caller can supply active submission evidence."""
    intents = recognize(text, active_exercise=active_exercise)
    command = _request_line(text)

    def bind(name, value):
        if context.get(name) is not None and context[name] != value:
            raise ValueError("EXACT_PROMPT_MISMATCH")
        context[name] = value

    identifiers = re.findall(r"\b(?:WR|SP|QSET|PASSAGE|READING-MOCK|EX-AUTH)-[A-Z0-9-]+", command.upper())
    if ASSESSMENT_INTENTS.intersection(intents):
        for skill in re.findall(r"\b(reading|writing|speaking|listening)\b", command):
            bind("skill", skill)
        if active := context.get("exercise_id"):
            for identifier in identifiers:
                if (_reading_id(identifier) or identifier) != (_reading_id(active) or active):
                    raise ValueError("EXACT_PROMPT_MISMATCH")
    if any(ROUTER["intents"][intent].get("material") in ("reading", "writing", "speaking")
           for intent in intents):
        for identifier in identifiers:
            bind("item", identifier)
        for name, number in re.findall(r"\b(task|part)\s*-?\s*(\d+)\b", command):
            bind("part", f"{name}-{number}")
        if "PRACTICE_READING_MOCK" in intents:
            for number in re.findall(r"\b(?:mock(?: reading)?|thi thử reading)\s*(?:số\s*|#)?(\d+)\b", command):
                bind("item", f"READING-MOCK-AUTH-{int(number):03d}")
    if any("topic_catalog" in MATERIALS.get(ROUTER["intents"][intent].get("material"), {})
           for intent in intents):
        for topic in re.findall(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", command):
            bind("topic", topic)
        for identifier in identifiers:
            if identifier.startswith("EX-AUTH-"):
                bind("item", identifier)
    return plan(intents, active_exercise=active_exercise, **context)


def _productive_task(material, item, part):
    route = MATERIALS[material]
    if material == "writing":
        if item is None:
            item = route["task_ids"].get(part or route["default_part"])
        selected = route["task_parts"].get(item)
        if not selected or (part is not None and part != selected):
            raise ValueError("EXACT_PROMPT_MISMATCH")
    else:
        item = route["task_id"] if item is None else item
        selected = part or route["default_part"]
        if selected not in route["part_keys"]:
            raise ValueError("EXACT_PROMPT_MISMATCH")
    if item not in route["task_catalog"]:
        raise ValueError("EXACT_PROMPT_MISMATCH")
    return item, selected, route["task_catalog"][item]


def _reading_id(item):
    for qset, entry in MATERIALS["reading"]["task_catalog"].items():
        alias = entry.get("mock") or entry["passages"][0]
        if item in (qset, Path(alias).stem):
            return qset
    return None


def _exercise(route, exercise_id, topic=None):
    for name, entry in route["exercise_catalog"].items():
        if (topic is None or name == topic) and exercise_id in entry["item_counts"]:
            return name, entry
    raise ValueError("EXERCISE_UNAVAILABLE")


def _language_key(skill, task, topic, ref, read, submitted, answers):
    """A shared answer file stays concealed until all of its exercises are complete."""
    try:
        name, entry = _exercise(MATERIALS[skill], task, topic)
        if (not _complete_answers(submitted, answers) or not callable(read)
                or not isinstance(ref, dict) or ref.get("source_id") != task
                or ref.get("path") != entry["prompt"] or not re.fullmatch(r"[a-f0-9]{40}", ref["commit"])
                or not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", ref["repository"])):
            return None
        prompt = read(dict(ref))
        if prompt["module"] != skill or prompt["topic_id"] != name or prompt["hidden_key"] is not True:
            return None
        expected = [f"{eid}:{n}" for eid, count in entry["item_counts"].items() for n in range(1, count + 1)]
        actual = [f"{ex['exercise_id']}:{item['num']}" for ex in prompt["exercises"] for item in ex["items"]]
        if expected == actual and set(submitted) == set(expected):
            return entry["key_after_submission"]
    except (KeyError, TypeError, ValueError, OSError):
        return None
    return None


def material_paths(material, topic=None, item=None, part=None, *, selection=None):
    route = MATERIALS[material]
    if "topic_catalog" in route:
        if item is not None:
            return [_exercise(route, item, topic)[1]["prompt"]]
        selected = route["default"] if topic is None else topic
        if not isinstance(selected, str) or selected not in route["topic_catalog"]:
            raise ValueError("INVALID_TOPIC")
        return [route["topic_catalog"][selected]]
    if material in ("writing", "speaking"):
        item, selected, path = _productive_task(material, item, part)
        if selection == "exemplar":
            if item not in route["exemplars"]:
                raise ValueError("EXEMPLAR_UNAVAILABLE")
            return [path, route["exemplars"][item]]
        if selection == "tts":
            tts = route["tts"]
            if part is not None and selected != tts["part"]:
                raise ValueError("TTS_UNAVAILABLE")
            return [tts["manifest"], tts["asset"].format(id=item)]
        asset = route.get("visuals", {}).get(item, {}).get("asset_path")
        return [path, asset] if asset else [path]
    if material == "reading":
        mock = selection == "mock"
        if item is None:
            item = route["default_mock" if mock else "default"]
        entry = route["task_catalog"].get(_reading_id(item))
        if entry:
            if mock and "mock" not in entry:
                raise ValueError("INVALID_MATERIAL_ID")
            metadata = [entry["mock"]] if "mock" in entry else []
            return [*metadata, *entry["passages"], entry["questions"]]
        if mock:
            raise ValueError("INVALID_MATERIAL_ID")
    if item is not None:
        pattern = {
            "reading": r"PASSAGE-VOL[0-9]{2}-[0-9]{2}-RD0[1-3]",
            "listening": r"VOL[0-9]{2}",
        }.get(material)
        if not pattern or not re.fullmatch(pattern, item):
            raise ValueError("INVALID_MATERIAL_ID")
        return [route["indexed"].format(id=item)]
    return route["prompt"]


def resolve_prompt(material, *, part=None, task_id=None, source_ref=None, read_prompt=None):
    """Resolve one exact Writing Task or Speaking Part against a pinned source ref."""
    if material not in {"writing", "speaking"}:
        raise ValueError("EXACT_PROMPT_UNAVAILABLE")
    route = MATERIALS[material]
    expected_id, selected_part, path = _productive_task(material, task_id, part)
    if (not isinstance(source_ref, dict) or source_ref.get("path") != path
            or source_ref.get("source_id") != expected_id
            or not isinstance(source_ref.get("commit"), str)
            or not re.fullmatch(r"[0-9a-f]{40}", source_ref["commit"])
            or not isinstance(source_ref.get("repository"), str)
            or not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", source_ref["repository"])
            or not isinstance(source_ref.get("locator"), str) or not source_ref["locator"]):
        raise ValueError("PROMPT_REF_MISMATCH")
    if read_prompt is None:
        raise ValueError("PINNED_PROMPT_READER_REQUIRED")
    # The adapter reads the exact repository, commit and path; do not substitute local HEAD.
    prompt = read_prompt(dict(source_ref))
    if (not isinstance(prompt, dict) or prompt.get("skill") != material
            or prompt.get("module", prompt.get("track")) != "academic"):
        raise ValueError("EXACT_PROMPT_MISMATCH")
    result = {"skill": material, "task_id": expected_id, "part": selected_part,
              "path": path, "source_ref": dict(source_ref)}
    if material == "writing":
        if prompt.get("task_id") != expected_id or prompt.get("part") != selected_part:
            raise ValueError("EXACT_PROMPT_MISMATCH")
        content = prompt.get("prompt")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("EXACT_PROMPT_UNAVAILABLE")
        if selected_part == "task-1":
            visual = route["visuals"][expected_id]
            data = prompt.get(visual["field"])
            if not isinstance(data, dict) or not data or data.get("asset_path") != visual.get("asset_path"):
                raise ValueError("EXACT_VISUAL_UNAVAILABLE")
            # Asset paths here are locators only. The adapter still has to
            # fetch the SVG at this exact source commit before displaying it.
            result["visual"] = {visual["field"]: data}
    else:
        part_key = route["part_keys"][selected_part]
        if prompt.get("speaking_set_id") != expected_id or not part_key or part_key not in prompt:
            raise ValueError("EXACT_PROMPT_MISMATCH")
        content = prompt[part_key]
        if not isinstance(content, dict):
            raise ValueError("EXACT_PROMPT_UNAVAILABLE")
    return {**result, "prompt_content": content}


def plan(intents, *, active_session=False, active_exercise=False, in_chat_resume=False, topic=None, item=None,
         part=None, skill=None, submitted_ids=(), submitted_answers=None, exercise_id=None, eligible_ids=(), tracked=True,
         prompt_ref=None, read_prompt=None, initialized=True):
    """Return purpose-grouped paths. Use source_branch(path) to pin each read."""
    intents = [f"PRACTICE_{skill.upper()}" if intent == "START_PRACTICE" and skill
               else ROUTER["aliases"].get(intent, intent) for intent in intents]
    if tracked and not active_session and any(intent in ROUTER["tracked"] for intent in intents):
        intents.insert(0, "START_LEARNING")
        if not initialized:
            intents.insert(0, "INITIALIZE_FORK")
    if active_session:
        intents = [intent for intent in intents if intent not in ("START_LEARNING", "INITIALIZE_FORK")]
    # A sample is a teaching aid outside the attempt. A simultaneous submission
    # request does not establish that a complete response has been received.
    assessing = bool(ASSESSMENT_INTENTS.intersection(intents))
    defer_exemplar = active_exercise or "PRACTICE_WRITING" in intents or assessing
    instructions, learning, state, answers = list(ENTRY), [], [], []
    for intent in intents:
        route = ROUTER["intents"][intent]
        if contract := route.get("contract"):
            instructions.append(ROUTER["contracts"][contract])
        if "state" in route and not (intent == "RESUME_SESSION" and in_chat_resume):
            state.extend(ROUTER["state"][route["state"]])
        learning.extend(route.get("content", []))
        if material := route.get("material"):
            if route.get("selection") == "exemplar" and defer_exemplar:
                continue
            selected = item
            if exercise_id is not None and (material in ("reading", "writing", "speaking")
                                            or "exercise_catalog" in MATERIALS[material]):
                if item is not None and item != exercise_id and not (
                        material == "reading" and _reading_id(item) and _reading_id(item) == _reading_id(exercise_id)):
                    raise ValueError("EXACT_PROMPT_MISMATCH")
                selected = exercise_id
            learning.extend(material_paths(material, topic, selected, part, selection=route.get("selection")))

    # Collapse compound submissions into one scope check. A request for an
    # estimate selects the evidence requirements; it cannot supply the evidence.
    band = score_request(intents) == "band_estimate"
    if assessing:
        assessment = ROUTER["assessment"]
        instructions.append(assessment["rules"])
        if skill in ("writing", "speaking") and (submitted_ids or band):
            instructions.append(MATERIALS[skill]["rubric"])
            if band:
                learning.append(MATERIALS[skill]["scoring_rubric"])
                learning.extend(assessment["productive_band_sources"].values())
        elif exercise_id and "exercise_catalog" in MATERIALS.get(skill, {}):
            if key := _language_key(skill, exercise_id, topic, prompt_ref, read_prompt,
                                    submitted_ids, submitted_answers):
                answers.append(key)
        elif submitted_ids and exercise_id and skill in ("reading", "listening"):
            # eligible_ids is retained for compatibility, never used as authority.
            task = (_reading_id(exercise_id) or exercise_id) if skill == "reading" else exercise_id
            answers.append(ROUTER["assessment_catalog"])
            if key := key_route(skill, task, prompt_ref, submitted_ids, read_prompt,
                                submitted_answers=submitted_answers):
                answers.append(key)
                entry = ASSESSMENT_CATALOG.get(task, {})
                if (band and skill == "reading" and entry.get("objective_score_allowed") is True
                        and entry.get("question_count") == len(submitted_ids) == 40
                        and entry.get("band_table_id")):
                    learning.append(MATERIALS["reading"]["band_table"])
    return {kind: tuple(dict.fromkeys(paths)) for kind, paths in (
        ("instructions", instructions), ("learning", learning), ("state", state), ("answers", answers),
    )}
