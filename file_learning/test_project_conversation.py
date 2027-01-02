"""Project dialogue against installed materials, owner Issues and real storage code.

Only GitHub transport and learner responses are synthetic. No external Issue is opened.
"""
from copy import deepcopy
import json
import re
import unittest
from uuid import UUID

from file_learning.assessment import ASSESSMENT_CATALOG, assess_practice
from file_learning.github_worker import CONTENT_BRANCH, execute_worker_event
from file_learning.records import canonical
from file_learning.routing import ROOT, ROUTER, plan_request, recognize, score_request
from file_learning.storage import (
    ACTIVE, CHECKPOINT, MANIFEST, _ledger, _verify_receipt, receipt_path, record,
)
from file_learning.test_public_fork import (
    ForkMemoryStore, TEMPLATE_SHA, make_init_request, make_issue_event, make_repo_meta, make_request,
)
from file_learning.test_records import observation
from file_learning.test_storage import NOW, OPENED, SAVE, SESSION


class TutorStore(ForkMemoryStore):
    def read_assessment_source(self, ref):
        self.verify_source(ref)
        if ref["commit"] != self.branches[CONTENT_BRANCH]:
            raise ValueError("ASSESSMENT_CONTENT_SCOPE")
        self.reads.append(ref["path"])
        return json.loads(self.read(ref["commit"], ref["path"]))


class ProjectConversationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.material = {p.relative_to(ROOT).as_posix(): p.read_bytes()
                        for p in (ROOT / "knowledge").rglob("*") if p.is_file()}

    def setUp(self):
        self.meta = make_repo_meta("alice/my-ielts", 1001, owner_login="alice", owner_id=501)
        self.store = TutorStore(self.meta, template_commits={TEMPLATE_SHA: self.material})
        self.store.reads = []
        self.assertEqual(recognize("Bắt đầu buổi học"), ("START_LEARNING",))
        init = self.issue(1, make_init_request(1001, timezone="Asia/Ho_Chi_Minh"), "INITIALIZED")
        self.installation = init["installation_id"]
        self.content = self.store.branches[CONTENT_BRANCH]
        self.issue(2, make_request("start", {
            "installation_id": self.installation, "session_id": SESSION,
            "base_revision": 0, "purpose": "IELTS Academic",
        }), "LOCKED")
        self.active = self.store.head()

    def issue(self, number, request, status):
        code, result = execute_worker_event(
            self.store, make_issue_event(self.meta, request, issue_number=number),
            event_name="issues", actor="alice", ref="refs/heads/main", sha=TEMPLATE_SHA,
            now=OPENED if number < 3 else NOW,
        )
        self.assertEqual((code, result["status"]), (0, status), result)
        return result

    def ref(self, path, task):
        return {"repository": self.store.repository, "path": path, "commit": self.content,
                "source_id": task, "locator": task}

    def attempt(self, skill, task, prompt, scope, evidence, rubric, index):
        row = observation()
        row.update(kind="practice_attempt", timezone="Asia/Ho_Chi_Minh", utc_offset_seconds=25200,
                   local_date="2024-03-01", observation_id=str(UUID(int=1200 + index)),
                   source_refs=[self.ref(prompt, task)], payload={
                       "skill": skill, "task_id": task, "evidence": evidence,
                       "submitted_scope": scope, "limitations": [], "modality": "text",
                       "rubric_ref": rubric, "score": None,
                       "score_request": score_request(recognize("Nộp bài và chấm band")),
                   })
        return row

    def request(self, rows):
        self.assertEqual(recognize("Lưu kết quả buổi học"), ("SAVE_SESSION",))
        self.assertEqual(self.store.head(), self.active)
        return make_request("save", {
            "installation_id": self.installation, "session_id": SESSION, "base_revision": 1,
            "lock_generation": 1, "save_id": SAVE, "observations": rows,
            "checkpoint": "Review the missed questions and rewrite one paragraph.",
        })

    def verify_save(self, rows):
        request = self.request(rows)
        before = deepcopy(request)
        result = self.issue(3, request, "SAVED")
        self.assertEqual(request, before)
        head = self.store.head()
        path = receipt_path(SAVE)
        receipt = record(self.store, head, path)
        verified = _verify_receipt(self.store, path, receipt, before, expected_commit=head)
        self.assertEqual(verified["receipt"], result["receipt"])
        self.assertEqual(receipt["counts"], {"practice_attempt": len(rows)})
        self.assertEqual(record(self.store, head, MANIFEST)["sequence"], len(rows))
        self.assertIsNone(record(self.store, head, ACTIVE)["session"])
        ledger, _ = _ledger(self.store, head)
        self.assertEqual(ledger, [dict(row, sequence=i) for i, row in enumerate(rows, 1)])
        resume = plan_request("Tiếp tục học")
        self.assertIn(CHECKPOINT, resume["state"])
        self.assertEqual(record(self.store, head, CHECKPOINT)["checkpoint"]["next_action"],
                         before["payload"]["checkpoint"])
        # Redelivery of the very same Issue must not add a second publication.
        self.issue(3, before, "SAVED")
        self.assertEqual(self.store.head(), head)
        self.store.receipt_edits.add(path)
        with self.assertRaisesRegex(ValueError, "PUBLICATION_UNCERTAIN"):
            _verify_receipt(self.store, path, receipt, before)

    def test_mock_submit_in_stages_convert_and_save_raw_only(self):
        task = "QSET-MOCK-AUTH-RD003"
        entry = ASSESSMENT_CATALOG[task]
        assigned = plan_request("Luyện Reading mock 3", active_session=True)
        self.assertIn(entry["prompt_path"], assigned["learning"])
        self.assertFalse(assigned["answers"])
        ids = entry["question_ids"]
        # The test author prepares a fixed learner script. Tutor reads are tracked separately.
        key = json.loads(self.material[entry["path"]])["answers"]
        answers = {qid: key[qid]["target_value"] if i < 30 else "incorrect"
                   for i, qid in enumerate(ids)}
        row = self.attempt("reading", task, entry["prompt_path"], ids, canonical(answers).decode(),
                           self.ref(entry["path"], task), 0)
        def submit(scope, answer_map):
            return plan_request("Nộp bài và chấm band", active_session=True, active_exercise=True,
                                skill="reading", exercise_id=task, submitted_ids=scope,
                                submitted_answers=answer_map, prompt_ref=row["source_refs"][0],
                                read_prompt=self.store.read_assessment_source)
        for scope, partial in [(ids[:-1], dict(list(answers.items())[:-1])),
                               (ids, {**answers, ids[-1]: "  "}), (ids + ids[:1], answers)]:
            self.assertNotIn(entry["path"], submit(scope, partial)["answers"])
            incomplete = deepcopy(row)
            incomplete["payload"].update(submitted_scope=scope, evidence=canonical(partial).decode())
            self.assertIsNone(assess_practice(incomplete, self.store.read_assessment_source)["score"])
            self.assertNotIn(entry["path"], self.store.reads)
        allowed = submit(ids, answers)
        self.assertIn(entry["path"], allowed["answers"])
        self.assertNotIn(entry["path"], self.store.reads)
        feedback_only = deepcopy(row)
        feedback_only["payload"]["score_request"] = score_request(
            recognize("Nộp bài, chỉ nhận xét, không chấm điểm"))
        self.assertEqual(feedback_only["payload"]["score_request"], "qualitative")
        self.assertIsNone(assess_practice(feedback_only, self.store.read_assessment_source)["score"])
        self.assertNotIn(entry["path"], self.store.reads)
        result = assess_practice(row, self.store.read_assessment_source)
        self.assertEqual(result["score"]["value"], 30, result)
        self.assertEqual(result["conversion"]["band"], 7.0)
        self.assertTrue(result["conversion"]["display_only"])
        self.assertIn(result["conversion"]["table_path"], allowed["learning"])
        row["payload"]["score"] = result["score"]
        self.verify_save([row])
        self.assertNotIn("conversion", _ledger(self.store, self.store.head())[0][0]["payload"])

    def test_writing_speaking_block_bands_and_save_real_scope(self):
        rows = []
        for i, (message, skill, task, scope, excerpt) in enumerate((
            ("Luyện Writing WR-AUTH-T1-006", "writing", "WR-AUTH-T1-006", "task-1",
             "All three countries recycled a larger share of household waste in 2020 than in 2000."),
            ("Luyện Speaking SP-AUTH-009 Part 2", "speaking", "SP-AUTH-009", "part-2",
             "I first heard about the event from a neighbour who had helped organise it."),
        )):
            assigned = plan_request(message, active_session=True)
            prompt = next(p for p in assigned["learning"] if p.endswith(task + ".json"))
            if skill == "writing":
                self.assertIn(ROUTER["materials"][skill]["visuals"][task]["asset_path"], assigned["learning"])
            feedback = plan_request("Nộp bài và chấm band", active_exercise=True, active_session=True,
                                    exercise_id=task, skill=skill, submitted_ids=[scope])
            rubric = ROUTER["materials"][skill]["scoring_rubric"]
            self.assertIn(rubric, feedback["learning"])
            self.assertTrue(any("human-calibration-manifest" in p for p in feedback["learning"]))
            rubric_id = (ROOT / rubric).read_text().splitlines()[1].removeprefix("id: ")
            row = self.attempt(skill, task, prompt, [scope], excerpt, self.ref(rubric, rubric_id), i)
            row["payload"]["limitations"] = ["under_minimum"] if i == 0 else ["text_only"]
            result = assess_practice(row, self.store.read_assessment_source)
            self.assertEqual(result["score_status"], "blocked")
            self.assertIsNone(result["score"])
            self.assertTrue(result["human_review_required"])
            if skill == "speaking":
                demo = plan_request("Luyện Speaking với TTS SP-AUTH-009", active_session=True)
                mp3 = next(p for p in demo["learning"] if p.endswith(".mp3"))
                synthetic = deepcopy(row)
                synthetic["source_refs"].append(self.ref(mp3, task))
                synthetic["payload"]["modality"] = "audio"
                flags = assess_practice(synthetic, self.store.read_assessment_source)["validity_flags"]
                self.assertIn("tts_training_only", flags)
            rows.append(row)
        self.verify_save(rows)


class ProjectInstructionTests(unittest.TestCase):
    def test_learning_docs_refer_to_distributed_material(self):
        docs = [ROOT / name for name in ("SETUP.md", "README.md", "ROADMAP.md")]
        for directory in ("agent-runtime", "rules", "knowledge", "principles"):
            docs.extend((ROOT / directory).rglob("*.md"))
        for doc in docs:
            for link in re.findall(r"\]\(([^ )]+)", doc.read_text(encoding="utf-8")):
                if not link.startswith(("https://", "http://", "#")):
                    target = (doc.parent / link.split("#", 1)[0]).resolve()
                    self.assertTrue(target.is_relative_to(ROOT) and target.exists(), (doc, link))

    def test_mock_and_prompt_metadata_agree_with_save_and_display_modes(self):
        for task, item in ROUTER["materials"]["reading"]["task_catalog"].items():
            if "mock" not in item:
                continue
            for path in (item["mock"], item["questions"]):
                data = json.loads((ROOT / path).read_text(encoding="utf-8"))
                self.assertEqual(data["question_set_id"], task)
                policy = data["scoring"]
                self.assertEqual(policy["score_status"], "objective_practice")
                self.assertEqual(policy["raw_maximum"], 40)
                self.assertFalse(policy["official"])
                self.assertEqual(policy["table_id"], ASSESSMENT_CATALOG[task]["band_table_id"])
                self.assertEqual(policy["conversion"], {"score_status": "practice_estimate",
                                 "explicit_request_required": True, "display_only": True})

    def test_paste_budget_and_required_safeguards(self):
        body = (ROOT / "agent-runtime/PROJECT.md").read_text(encoding="utf-8")
        self.assertLess(len(body), 7500)
        configured = body.replace("<OWNER>", "a" * 39).replace("<PERSONAL_REPO>", "b" * 100)
        configured = configured.replace("<IANA_TIMEZONE>", "America/Argentina/ComodRivadavia")
        self.assertLess(len(configured.replace("\n", "\r\n")), 7500)
        for required in ("assessment.json", "ESTIMATE_BAND", "score=null", "SE-07",
                         "SAVE_VERIFIED", "learning-content", "learning-state", "SHA-256"):
            self.assertIn(required, body)
        for path in ROUTER["contracts"].values():
            self.assertIn(path.split("/")[-1], body)
