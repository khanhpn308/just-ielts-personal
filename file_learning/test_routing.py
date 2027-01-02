import unittest
from hashlib import sha256
from pathlib import Path

from file_learning.assessment import (
    ASSESSMENT_CATALOG, PRODUCTIVE_CALIBRATION_PATH, PRODUCTIVE_FIXTURE_PATH, PRODUCTIVE_RUBRICS,
)
from file_learning.identity import lexical_id, lexical_key, validate_lexical_key
from file_learning.q02_progress import AUTHORIZED_TASKS
from file_learning.routing import (
    MATERIALS, ROOT, ROUTER, document, plan, plan_request, recognize, resolve_prompt, score_request,
    source_branch,
)


def pinned(path, task):
    return dict(repository="example/fixture", commit="a" * 40, path=path, source_id=task, locator=task)


class RoutingTests(unittest.TestCase):
    def test_natural_intents_and_compound(self):
        samples = {
            "Học từ vựng": "LEARN_VOCABULARY",
            "Học chủ đề Environment": "LEARN_TOPIC",
            "Hôm nay học gì?": "GET_STUDY_PLAN",
            "Hôm nay ôn gì?": "REVIEW_DUE",
            "Luyện Reading": "PRACTICE_READING",
            "Chấm bài Writing": "SUBMIT_ANSWERS",
            "Xem lỗi sai": "REVIEW_ERRORS",
            "Xem tiến độ": "GET_PROGRESS",
            "Lưu kết quả buổi học": "SAVE_SESSION",
            "Tiếp tục học": "RESUME_SESSION",
            "Cập nhật học liệu": "SYNC_UPSTREAM",
        }
        for phrase, intent in samples.items():
            self.assertEqual(recognize(phrase), (intent,))
        self.assertEqual(recognize("Xem lộ trình và học từ vựng"), ("GET_ROADMAP", "LEARN_VOCABULARY"))
        self.assertEqual(recognize('“Lưu kết quả buổi học” là câu gì?'), ())
        self.assertEqual(recognize("My answer is TRUE.", active_exercise=True), ("SUBMIT_ANSWERS",))

    def test_scope_and_development_exclusion(self):
        for intent in ROUTER["intents"]:
            with self.subTest(intent=intent):
                route = plan([intent])
                self.assertEqual(route["answers"], ())
                for path in (*route["instructions"], *route["learning"]):
                    self.assertTrue((ROOT / path).is_file(), path)
                    self.assertNotIn(path.split("/")[0], {"docs", "pilot", "file_learning", ".github"})
                    self.assertNotIn("answer_keys", path)
                    self.assertNotIn("transcripts", path)
        self.assertEqual(plan(["GET_STUDY_PLAN", "GET_ROADMAP"])["state"], ())
        self.assertEqual(len(plan(["PRACTICE_READING", "LEARN_VOCABULARY"])["state"]), 5)
        self.assertEqual(plan(["LEARN_VOCABULARY"], active_session=True)["state"], ())
        reading = plan(["START_PRACTICE"], skill="reading", tracked=False)
        self.assertEqual((reading["state"], reading["answers"]), ((), ()))
        self.assertIn("knowledge/reading/passages/PASSAGE-AUTH-RD01.json", reading["learning"])
        self.assertEqual(plan(["RESUME_SESSION"], in_chat_resume=True)["state"], ())
        self.assertEqual(plan(["LEARN_TOPIC"], topic="environment_and_climate")["learning"],
                         ("knowledge/vocabulary/topics/environment_and_climate.json",))

    def test_answer_paths_after_matching_complete_submission(self):
        exercise = "QSET-AUTH-RD01"
        key = document(ROUTER["assessment_catalog"])[exercise]
        self.assertEqual(plan(["PRACTICE_READING"], exercise_id=exercise)["answers"], ())
        from file_learning.assessment import binding
        path = binding("reading", exercise)[0]
        ref = dict(repository="example/fixture", commit="a"*40, path=path, source_id=exercise)
        prompt = {"skill":"reading","question_set_id":exercise,
                  "groups":[{"questions":[{"question_id":x} for x in key["question_ids"]]}]}
        args = dict(skill="reading", exercise_id=exercise, prompt_ref=ref,
                    read_prompt=lambda _: prompt, submitted_answers=dict.fromkeys(key["question_ids"], "example"))
        self.assertNotIn(key["path"], plan(["SUBMIT_ANSWERS"], **args,
                                           submitted_ids=key["question_ids"][:1])["answers"])
        self.assertEqual(plan(["SUBMIT_ANSWERS"], **args,
                              submitted_ids=key["question_ids"])["answers"][-1], key["path"])
        route = plan(["SUBMIT_ANSWERS"], skill="writing", submitted_ids=["essay"])
        self.assertEqual(route["state"], ())
        self.assertTrue(route["instructions"][-1].startswith("knowledge/writing/"))
        self.assertFalse(any("speaking" in path for path in route["instructions"]))

    def test_language_catalog_matches_all_installed_topics_and_exercises(self):
        total_topics, total_files, total_exercises = 0, 0, 0
        for bank, intent in (("vocabulary", "LEARN_VOCABULARY"), ("paraphrases", "LEARN_PARAPHRASE"),
                             ("grammar", "LEARN_GRAMMAR"), ("collocations", "LEARN_COLLOCATIONS")):
            root = ROOT / "knowledge" / bank
            topics = {p.stem: p.relative_to(ROOT).as_posix() for p in (root / "topics").glob("*.json")}
            self.assertEqual(MATERIALS[bank]["topic_catalog"], topics)
            for topic, path in topics.items():
                self.assertEqual(plan([intent], topic=topic)["learning"], (path,))
            total_topics += len(topics)
            files = list((root / "exercises").glob("*.json"))
            self.assertEqual(len(files), len(MATERIALS[bank]["exercise_catalog"]))
            total_files += len(files)
            for file in files:
                path = file.relative_to(ROOT).as_posix()
                prompt = document(path)
                topic = prompt["topic_id"]
                entry = MATERIALS[bank]["exercise_catalog"][topic]
                key = entry["key_after_submission"]
                self.assertEqual(entry["prompt"], path)
                self.assertTrue(document(key)["concealed_during_practice"])
                ids = [f"{e['exercise_id']}:{i['num']}" for e in prompt["exercises"] for i in e["items"]]
                self.assertEqual(set(ids), {f"{e['exercise_id']}:{n}" for e in document(key)["answer_keys"]
                                           for n in e["answers"]})
                for exercise in prompt["exercises"]:
                    total_exercises += 1
                    task = exercise["exercise_id"]
                    start = plan([intent], exercise_id=task, topic=topic)
                    self.assertEqual(start["learning"], (path,))
                    self.assertFalse(start["answers"])
                    args = dict(skill=bank, exercise_id=task, prompt_ref=pinned(path, task),
                                read_prompt=lambda ref: document(ref["path"]))
                    one_exercise = [q for q in ids if q.startswith(task + ":")]
                    for subset in (ids[:-1], one_exercise if len(prompt["exercises"]) > 1 else []):
                        self.assertFalse(plan(["SUBMIT_ANSWERS"], submitted_ids=subset,
                                              submitted_answers=dict.fromkeys(subset, "x"), **args)["answers"])
                    for bad in (None, dict.fromkeys(ids, " ")):
                        self.assertFalse(plan(["SUBMIT_ANSWERS"], submitted_ids=ids,
                                              submitted_answers=bad, **args)["answers"])
                    self.assertEqual(plan(["SUBMIT_ANSWERS"], submitted_ids=ids,
                                          submitted_answers=dict.fromkeys(ids, "x"), **args)["answers"], (key,))
        self.assertEqual((total_topics, total_files, total_exercises), (18, 9, 10))
        for topic in ("writing_task1_trends", "writing_task2_arguments"):
            self.assertEqual(plan_request("Học paraphrase " + topic)["learning"],
                             (f"knowledge/paraphrases/topics/{topic}.json",))
            with self.assertRaisesRegex(ValueError, "INVALID_TOPIC"):
                plan(["LEARN_GRAMMAR"], topic=topic)
        for topic in ("unknown_topic", "../secret", ""):
            with self.assertRaisesRegex(ValueError, "INVALID_TOPIC"):
                plan(["LEARN_VOCABULARY"], topic=topic)
        self.assertEqual(plan(["PRACTICE_READING"], item="PASSAGE-VOL01-01-RD03")["learning"],
                         ("indexes/reading/PASSAGE-VOL01-01-RD03.json",))
        self.assertEqual(plan(["PRACTICE_LISTENING"], item="VOL01")["learning"],
                         ("indexes/listening/VOL01.json",))

    def test_explicit_band_request_is_separate_from_feedback_and_targets(self):
        for text in ("Hãy chấm band Writing", "Chấm bài Speaking theo band IELTS",
                     "Bài Writing này được band mấy?", "Ước tính band giúp mình",
                     "Nộp bài và cho mình biết band", "Nộp bài. Ước lượng band Reading"):
            self.assertEqual(score_request(recognize(text)), "band_estimate", text)
        for text in ("Chấm bài Writing", "Nộp bài", "Luyện Speaking mục tiêu band 7.5",
                     "Chấm bài, không cần ước lượng band", "Đừng chấm band",
                     "Chấm band là gì?", "“Nộp bài và chấm band” là câu gì?",
                     "Nộp bài\nChấm band là nội dung trong bài viết."):
            self.assertIsNone(score_request(recognize(text, active_exercise=True)), text)
        for skill, rubric in PRODUCTIVE_RUBRICS.items():
            args = dict(skill=skill, submitted_ids=["response"])
            feedback = plan(["SUBMIT_ANSWERS"], **args)
            self.assertIn(MATERIALS[skill]["rubric"], feedback["instructions"])
            self.assertIn("rules/ielts-academic-assessment.md", feedback["instructions"])
            self.assertFalse(feedback["learning"])
            request = plan(recognize("Nộp bài và ước lượng band"), **args)
            self.assertEqual(request["instructions"].count(ROUTER["contracts"]["assess"]), 1)
            self.assertEqual(set(request["learning"]), {
                rubric, PRODUCTIVE_CALIBRATION_PATH, PRODUCTIVE_FIXTURE_PATH,
                "knowledge/assessment/ielts-academic-criteria-v1.json",
                "knowledge/assessment/human-calibration-manifest-v1.json",
            })
            self.assertFalse(request["answers"] or request["state"])
            for path in request["learning"]:
                self.assertTrue((ROOT / path).is_file(), path)
                self.assertEqual(source_branch(path), "learning-content")

    def test_branch_is_determined_by_path_not_read_purpose(self):
        for intent in ROUTER["intents"]:
            for paths in plan([intent]).values():
                for path in paths:
                    expected = ("learning-state" if path.startswith("progress/") else
                                "main" if path.startswith(("agent-runtime/", "rules/")) or path == "ROADMAP.md"
                                else "learning-content")
                    self.assertEqual(source_branch(path), expected, path)
        self.assertEqual(source_branch(ROUTER["assessment_catalog"]), "main")
        self.assertEqual(source_branch(MATERIALS["writing"]["rubric"]), "learning-content")
        for path in ("knowledge/../rules/x", ".github/workflows/file-learning.yml", "ROADMAP.md.bak"):
            with self.assertRaises(ValueError):
                source_branch(path)

    def test_qualitative_opt_out_suppresses_all_numbers_but_declining_conversion_keeps_raw(self):
        task = "QSET-MOCK-AUTH-RD001"
        entry = ASSESSMENT_CATALOG[task]
        args = dict(skill="reading", exercise_id=task, submitted_ids=entry["question_ids"],
                    submitted_answers=dict.fromkeys(entry["question_ids"], "example"),
                    prompt_ref=pinned(entry["prompt_path"], task), read_prompt=lambda ref: document(ref["path"]))
        for text in ("Nộp bài, chỉ nhận xét, không chấm điểm", "Chỉ góp ý Reading",
                     "Chấm bài Reading nhưng đừng cho điểm", "Chấm band và sau đó chỉ nhận xét",
                     "Chỉ nhận xét, không cần quy đổi band", "Feedback only"):
            with self.subTest(text=text):
                intents = recognize(text)
                self.assertEqual(score_request(intents), "qualitative")
                self.assertNotIn("ESTIMATE_BAND", intents)
                route = plan_request(text, **args)
                self.assertIn(entry["path"], route["answers"])
                self.assertNotIn(MATERIALS["reading"]["band_table"], route["learning"])
        for text in ("Chỉ chấm điểm thô", "Nộp bài, không cần quy đổi band",
                     "Chỉ tính điểm thô, không cần điểm band", "Chấm bài Reading, không chấm điểm band"):
            with self.subTest(text=text):
                self.assertIsNone(score_request(recognize(text)))
                self.assertIn(entry["path"], plan_request(text, **args)["answers"])
        self.assertEqual(score_request(["ESTIMATE_BAND", "FEEDBACK_ONLY"]), "qualitative")
        feedback = plan(["FEEDBACK_ONLY", "ESTIMATE_BAND"], skill="writing", submitted_ids=["essay"])
        self.assertIn(MATERIALS["writing"]["rubric"], feedback["instructions"])
        self.assertFalse(feedback["learning"])

    def test_explicit_selection_in_the_command_survives_routing(self):
        self.assertEqual(plan_request("Luyện Reading mock số 3"),
                         plan(["PRACTICE_READING_MOCK"], item="READING-MOCK-AUTH-003"))
        self.assertEqual(plan_request("Luyện Speaking SP-AUTH-009 Part 2"),
                         plan(["PRACTICE_SPEAKING"], item="SP-AUTH-009", part="part-2"))
        self.assertEqual(plan_request("Xem bài mẫu Writing Task 1"),
                         plan(["VIEW_WRITING_EXEMPLAR"], part="task-1"))
        self.assertEqual(plan_request("Chấm band Writing", submitted_ids=["essay"]),
                         plan(["ESTIMATE_BAND"], skill="writing", submitted_ids=["essay"]))
        self.assertEqual(plan_request("Nộp bài\nChấm band Reading", skill="writing"),
                         plan(["SUBMIT_ANSWERS"], skill="writing"))
        for text in ("Luyện Writing Task 2 WR-AUTH-T1-003", "Luyện Reading mock 12",
                     "Luyện Speaking SP-AUTH-002 và SP-AUTH-009", "Luyện Speaking Part 4"):
            with self.assertRaises(ValueError, msg=text):
                plan_request(text)
        # Stating an ID without an active prompt is not proof of an attempt.
        self.assertFalse(plan_request("Ước lượng band Reading QSET-MOCK-AUTH-RD001",
                                      submitted_ids=["example"])["answers"])
        with self.assertRaisesRegex(ValueError, "EXACT_PROMPT_MISMATCH"):
            plan_request("Chấm band Reading QSET-MOCK-AUTH-RD002", exercise_id="QSET-MOCK-AUTH-RD001")

    def test_all_drills_and_mocks_match_published_groups_and_isolate_keys(self):
        questions = sorted((ROOT / "knowledge/reading/questions").glob("QSET-*AUTH-RD*.json"))
        self.assertEqual(len(questions), 10)
        self.assertEqual(set(MATERIALS["reading"]["task_catalog"]), {f.stem for f in questions})
        table = MATERIALS["reading"]["band_table"]
        for file in questions:
            task, path = file.stem, file.relative_to(ROOT).as_posix()
            with self.subTest(task=task):
                prompt = document(path)
                catalog = ASSESSMENT_CATALOG[task]
                alias = prompt["passage_id"]
                is_mock = alias.startswith("READING-MOCK-")
                linked = []
                if is_mock:
                    metadata = f"knowledge/reading/mocks/{alias}.json"
                    linked.append(metadata)
                    mock = document(metadata)
                    self.assertEqual(mock["question_set_id"], task)
                    self.assertEqual(mock["answer_key_path"], catalog["path"])
                    self.assertEqual(document(table)["table_id"], catalog["band_table_id"])
                    passages = [section["passage_id"] for section in mock["sections"]]
                    self.assertEqual(len(passages), 3)
                else:
                    passages = [alias]
                linked += [f"knowledge/reading/passages/{pid}.json" for pid in passages]
                for selection in (task, alias):
                    start = plan(["PRACTICE_READING"], item=selection, tracked=False)
                    self.assertEqual(start["learning"], (*linked, path))
                    self.assertEqual(start["answers"], ())
                self.assertIs(catalog["objective_score_allowed"], is_mock)
                ids = [q["question_id"] for g in prompt["groups"] for q in g["questions"]]
                self.assertEqual(ids, catalog["question_ids"])
                self.assertEqual(set(ids), set(document(catalog["path"])["answers"]))
                reads = []
                args = dict(skill="reading", exercise_id=task, prompt_ref=pinned(path, task),
                            read_prompt=lambda ref: reads.append(ref["path"]) or document(ref["path"]))
                for bad in ([], ids[:-1], ids + ids[:1], [*ids[:-1], "other"]):
                    denied = plan(["ESTIMATE_BAND"], submitted_ids=bad,
                                  submitted_answers=dict.fromkeys(bad, "example"), **args)
                    self.assertNotIn(catalog["path"], denied["answers"])
                    self.assertNotIn(table, denied["learning"])
                self.assertTrue(set(reads) <= {path})
                for bad_map in (None, {}, dict.fromkeys(ids, "  "), dict.fromkeys(ids, 1),
                                dict.fromkeys(ids[:-1], "example"), dict.fromkeys([*ids, "extra"], "example")):
                    denied = plan_request("Chấm band Reading", submitted_ids=ids,
                                          submitted_answers=bad_map, **args)
                    self.assertNotIn(catalog["path"], denied["answers"])
                    self.assertNotIn(table, denied["learning"])
                truncated = {**prompt, "groups": [{"questions": [{"question_id": ids[0]}]}]}
                rejected = plan(["SUBMIT_ANSWERS"], submitted_ids=ids[:1],
                                submitted_answers={ids[0]: "example"},
                                **{**args, "read_prompt": lambda ref: truncated})
                self.assertNotIn(catalog["path"], rejected["answers"])
                reads.clear()
                args["submitted_answers"] = dict.fromkeys(ids, "example")
                complete = plan(["SUBMIT_ANSWERS", "ESTIMATE_BAND"], submitted_ids=ids, **args)
                self.assertEqual(reads, [path])
                self.assertEqual(complete["answers"], (ROUTER["assessment_catalog"], catalog["path"]))
                self.assertEqual(table in complete["learning"], is_mock)
                self.assertNotIn(table, plan(["SUBMIT_ANSWERS"], submitted_ids=ids, **args)["learning"])
        self.assertEqual(len(plan(["PRACTICE_READING"])["learning"]), 2)
        self.assertEqual(len(plan(["PRACTICE_READING_MOCK"])["learning"]), 5)

    def test_one_productive_prompt_at_a_time_including_all_visuals_and_parts(self):
        for skill, count in (("writing", 21), ("speaking", 10)):
            catalog = MATERIALS[skill]["task_catalog"]
            self.assertEqual(len(catalog), count)
            self.assertEqual(set(catalog), {f.stem for f in (ROOT / "knowledge" / skill / "tasks").glob("*.json")})
            for task, path in catalog.items():
                prompt = document(path)
                parts = [prompt["part"]] if skill == "writing" else MATERIALS[skill]["part_keys"]
                for part in parts:
                    with self.subTest(task=task, part=part):
                        start = plan(["START_PRACTICE"], skill=skill, exercise_id=task, part=part)
                        selected = resolve_prompt(skill, part=part, task_id=task, source_ref=pinned(path, task),
                                                  read_prompt=lambda ref: document(ref["path"]))
                        paths = [path]
                        if part == "task-1":
                            field, = set(prompt) & {"map", "diagram", "line_graph", "bar_chart", "data_table"}
                            self.assertEqual(selected["visual"], {field: prompt[field]})
                            if field != "data_table":
                                paths.append(prompt[field]["asset_path"])
                                self.assertTrue((ROOT / paths[-1]).is_file())
                        if skill == "speaking":
                            self.assertEqual(selected["prompt_content"], prompt[part.replace("-", "_")])
                        self.assertEqual(start["learning"], tuple(paths))
                        self.assertFalse(start["answers"])
            self.assertEqual(len(plan(["START_PRACTICE"], skill=skill)["learning"]), 1)
        self.assertEqual(len(AUTHORIZED_TASKS), 37)
        for path in AUTHORIZED_TASKS:
            self.assertIn(Path(path).parent.name, ("tasks", "passages"))
            self.assertTrue((ROOT / path).is_file(), path)

    def test_explicit_exemplar_and_audio_routes_are_training_only(self):
        examples = sorted((ROOT / "knowledge/writing/exemplars").glob("*.json"))
        self.assertEqual(len(examples), 2)
        for file in examples:
            path = file.relative_to(ROOT).as_posix()
            task = document(path)["task_id"]
            route = plan(recognize("Xem bài mẫu Writing"), item=task)
            self.assertEqual(route["learning"], (MATERIALS["writing"]["task_catalog"][task], path))
            self.assertFalse(route["answers"])
            for live in (plan_request("Xem bài mẫu Writing", active_exercise=True, exercise_id=task),
                         plan_request("Luyện Writing và xem bài mẫu Writing", item=task),
                         plan(["VIEW_WRITING_EXEMPLAR", "SUBMIT_ANSWERS"], item=task),
                         plan(["ESTIMATE_BAND", "VIEW_WRITING_EXEMPLAR"], item=task, skill="writing")):
                self.assertNotIn(path, live["learning"])
                self.assertFalse(live["answers"])
        manifest = MATERIALS["speaking"]["tts"]["manifest"]
        assets = document(manifest)["assets"]
        self.assertEqual(len(assets), 10)
        for asset in assets:
            route = plan(recognize("Luyện Speaking với TTS"), item=asset["speaking_set_id"])
            self.assertEqual(route["learning"], (manifest, asset["path"]))
            self.assertFalse(route["answers"])
            self.assertEqual(asset["asset_role"], "training_only")
            self.assertIs(asset["pronunciation_scoring_allowed"], False)
            task = document(MATERIALS["speaking"]["task_catalog"][asset["speaking_set_id"]])
            self.assertEqual(task["tts_training"]["asset_path"], asset["path"])
            self.assertEqual(sha256((ROOT / asset["path"]).read_bytes()).hexdigest(), asset["sha256"])
        for intent, args in (
                ("VIEW_WRITING_EXEMPLAR", dict(item="WR-AUTH-T2-011")),
                ("PRACTICE_SPEAKING_TTS", dict(part="part-3")),
                ("PRACTICE_READING_MOCK", dict(item="QSET-AUTH-RD03")),
                ("PRACTICE_READING", dict(item="QSET-AUTH-RD07")),
                ("PRACTICE_WRITING", dict(item="WR-AUTH-T1-004", part="task-2")),
                ("PRACTICE_SPEAKING", dict(item="SP-AUTH-011"))):
            with self.assertRaises(ValueError):
                plan([intent], **args)

    def test_canonical_key_separates_kind_pos_and_sense(self):
        a = lexical_key("  Ｒｅｃｏｒｄ ", "verb", "store|audio")
        self.assertEqual(a, "record|verb|store%7Caudio")
        self.assertEqual(a, lexical_key("record", "verb", "store|audio"))
        validate_lexical_key("record", a)
        for invalid in ("record|verb|store%7caudio", "forage|verb|store%7Caudio"):
            with self.assertRaisesRegex(ValueError, "INVALID_LEXICAL_KEY"):
                validate_lexical_key("record", invalid)
        self.assertNotEqual(a, lexical_key("record", "noun", "store|audio"))
        self.assertNotEqual(a, lexical_key("record", "verb", "store%7Caudio"))
        self.assertNotEqual(lexical_id("vocabulary", a), lexical_id("collocation", a))
        self.assertEqual(lexical_id("vocabulary", a, {("vocabulary", a): "preserved"}), "preserved")
