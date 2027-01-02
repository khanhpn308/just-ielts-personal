"""Regression checks for authored public Reading practice content."""

import json
from pathlib import Path
import unittest

from file_learning.assessment import validate_new_practice
from file_learning.routing import document


ROOT = Path(__file__).resolve().parents[1]
READING = ROOT / "knowledge" / "reading"


class AuthoredReadingContentTests(unittest.TestCase):
    def test_authored_passages_have_consistent_word_counts_and_literal_quotes(self):
        for passage_id in (
            "PASSAGE-AUTH-RD01", "PASSAGE-AUTH-RD02", "PASSAGE-AUTH-RD03",
            "PASSAGE-AUTH-RD04", "PASSAGE-AUTH-RD05", "PASSAGE-AUTH-RD06",
        ):
            passage = json.loads(
                (READING / "passages" / f"{passage_id}.json").read_text(encoding="utf-8")
            )
            passage_text = " ".join(item["text"] for item in passage["paragraphs"])
            self.assertEqual(passage["word_count"], len(passage_text.split()))

            suffix = passage_id.rsplit("RD", 1)[1]
            answer_key = json.loads(
                (READING / "answer_keys" / f"ANS-PASSAGE-AUTH-RD{suffix}.json").read_text(
                    encoding="utf-8"
                )
            )
            for answer in answer_key["answers"].values():
                quote = answer.get("verbatim_quote")
                if quote:
                    self.assertIn(quote, passage_text)

    def test_rd02_is_self_contained_and_answer_aligned(self):
        passage = json.loads(
            (READING / "passages" / "PASSAGE-AUTH-RD02.json").read_text(encoding="utf-8")
        )
        question_set = json.loads(
            (READING / "questions" / "QSET-AUTH-RD02.json").read_text(encoding="utf-8")
        )
        answer_key = json.loads(
            (READING / "answer_keys" / "ANS-PASSAGE-AUTH-RD02.json").read_text(encoding="utf-8")
        )

        passage_text = " ".join(item["text"] for item in passage["paragraphs"])
        self.assertEqual(passage["word_count"], len(passage_text.split()))

        questions = [
            question
            for group in question_set["groups"]
            for question in group["questions"]
        ]
        question_ids = {question["question_id"] for question in questions}
        self.assertEqual(len(questions), 14)
        self.assertEqual(question_ids, set(answer_key["answers"]))

        for answer in answer_key["answers"].values():
            quote = answer.get("verbatim_quote")
            if quote:
                self.assertIn(quote, passage_text)
            if answer["question_type"] == "summary-completion":
                self.assertIn(answer["target_value"], passage_text)

        self.assertEqual(
            answer_key["answers"]["Q-AUTH-RD02-008"]["target_value"],
            "FALSE",
        )
        self.assertIn(
            "cannot replace every pipe",
            answer_key["answers"]["Q-AUTH-RD02-008"]["verbatim_quote"],
        )

    def test_full_original_mock_is_objectively_scoreable_as_practice_only(self):
        question_set = json.loads(
            (READING / "questions" / "QSET-MOCK-AUTH-RD001.json").read_text(encoding="utf-8")
        )
        answer_key = json.loads(
            (READING / "answer_keys" / "ANS-MOCK-AUTH-RD001.json").read_text(encoding="utf-8")
        )
        question_ids = [
            question["question_id"]
            for group in question_set["groups"]
            for question in group["questions"]
        ]
        self.assertEqual(len(question_ids), 40)
        answers = answer_key["answers"]
        self.assertEqual(set(question_ids), set(answers))
        ordered_questions = [
            question
            for group in question_set["groups"]
            for question in group["questions"]
        ]
        self.assertEqual(
            [question["number"] for question in ordered_questions],
            list(range(1, 41)),
        )
        self.assertEqual(
            [answers[question["question_id"]]["number"] for question in ordered_questions],
            list(range(1, 41)),
        )
        heading_group = next(
            group for group in question_set["groups"]
            if group["question_type"] == "matching-headings"
        )
        self.assertIn("Reading Passage 2", heading_group["instructions"])
        self.assertIn("boxes 9–13", heading_group["instructions"])
        tfng_group = next(
            group for group in question_set["groups"]
            if group["group_id"].endswith("RD02-G02")
        )
        self.assertIn("Reading Passage 2", tfng_group["instructions"])
        table_group = next(
            group for group in question_set["groups"]
            if group["question_type"] == "table-completion"
        )
        table_text = json.dumps(table_group["table"], ensure_ascii=False)
        for number in range(30, 35):
            self.assertIn(f"{number}. ______", table_text)
        self.assertNotIn("8. ______", table_text)
        metadata = json.loads(
            (READING / "mocks" / "READING-MOCK-AUTH-001.json").read_text(encoding="utf-8")
        )
        self.assertEqual(metadata["question_set_id"], question_set["question_set_id"])
        self.assertEqual(metadata["question_count"], 40)
        self.assertEqual(metadata["total_word_count"], 2155)
        source = lambda path, source_id: {
            "repository": "khanhpn308/just-ielts_learning",
            "commit": "a" * 40,
            "path": path,
            "source_id": source_id,
            "locator": source_id,
        }
        row = {
            "payload": {
                "skill": "reading",
                "task_id": "QSET-MOCK-AUTH-RD001",
                "evidence": json.dumps({q: answers[q]["target_value"] for q in question_ids}),
                "submitted_scope": question_ids,
                "limitations": [],
                "modality": "text",
                "rubric_ref": source(
                    "knowledge/reading/answer_keys/ANS-MOCK-AUTH-RD001.json",
                    "QSET-MOCK-AUTH-RD001",
                ),
                "score": {
                    "type": "objective_practice",
                    "value": 40,
                    "maximum": 40,
                    "provenance": "pinned_answer_key",
                },
            },
            "source_refs": [source(
                "knowledge/reading/questions/QSET-MOCK-AUTH-RD001.json",
                "QSET-MOCK-AUTH-RD001",
            )],
        }
        validate_new_practice(row, lambda ref: document(ref["path"]))

    def test_expanded_original_mocks_are_40_question_composites(self):
        for number in (2, 3, 4):
            mock_id = f"READING-MOCK-AUTH-{number:03d}"
            question_set = json.loads(
                (READING / "questions" / f"QSET-MOCK-AUTH-RD{number:03d}.json").read_text(
                    encoding="utf-8"
                )
            )
            answer_key = json.loads(
                (READING / "answer_keys" / f"ANS-MOCK-AUTH-RD{number:03d}.json").read_text(
                    encoding="utf-8"
                )
            )
            metadata = json.loads(
                (READING / "mocks" / f"{mock_id}.json").read_text(encoding="utf-8")
            )
            questions = [
                question
                for group in question_set["groups"]
                for question in group["questions"]
            ]
            group_ids = [group["group_id"] for group in question_set["groups"]]
            self.assertEqual(len(group_ids), len(set(group_ids)))
            self.assertEqual(len(questions), 40)
            self.assertEqual([q["number"] for q in questions], list(range(1, 41)))
            self.assertEqual(set(q["question_id"] for q in questions), set(answer_key["answers"]))
            self.assertEqual(question_set["passage_id"], mock_id)
            self.assertEqual(metadata["question_set_id"], question_set["question_set_id"])
            self.assertEqual(metadata["question_count"], 40)
            self.assertGreaterEqual(metadata["total_word_count"], 2150)
            self.assertLessEqual(metadata["total_word_count"], 2750)
            self.assertEqual(metadata["duration_minutes"], 60)
            for section in question_set["passages"]:
                passage = json.loads(
                    (READING / "passages" / f"{section['passage_id']}.json").read_text(
                        encoding="utf-8"
                    )
                )
                corpus = " ".join(paragraph["text"] for paragraph in passage["paragraphs"])
                self.assertEqual(passage["word_count"], len(corpus.split()))
            for question in questions:
                answer = answer_key["answers"][question["question_id"]]
                self.assertEqual(answer["number"], question["number"])
                quote = answer.get("verbatim_quote")
                if quote:
                    passages = [
                        json.loads(
                            (READING / "passages" / f"{section['passage_id']}.json").read_text(
                                encoding="utf-8"
                            )
                        )
                        for section in question_set["passages"]
                    ]
                    corpus = " ".join(
                        paragraph["text"]
                        for passage in passages
                        for paragraph in passage["paragraphs"]
                    )
                    self.assertIn(quote, corpus)

    def test_all_mock_catalogs_reproduce_a_complete_raw_score(self):
        source = lambda path, source_id: {
            "repository": "khanhpn308/just-ielts_learning",
            "commit": "a" * 40,
            "path": path,
            "source_id": source_id,
            "locator": source_id,
        }
        for number in range(1, 5):
            task_id = f"QSET-MOCK-AUTH-RD{number:03d}"
            question_set = json.loads(
                (READING / "questions" / f"{task_id}.json").read_text(encoding="utf-8")
            )
            answers = json.loads(
                (READING / "answer_keys" / f"ANS-MOCK-AUTH-RD{number:03d}.json").read_text(
                    encoding="utf-8"
                )
            )["answers"]
            ids = [q["question_id"] for group in question_set["groups"] for q in group["questions"]]
            row = {
                "payload": {
                    "skill": "reading", "task_id": task_id,
                    "evidence": json.dumps({question_id: answers[question_id]["target_value"] for question_id in ids}),
                    "submitted_scope": ids, "limitations": [], "modality": "text",
                    "rubric_ref": source(f"knowledge/reading/answer_keys/ANS-MOCK-AUTH-RD{number:03d}.json", task_id),
                    "score": {"type": "objective_practice", "value": 40, "maximum": 40, "provenance": "pinned_answer_key"},
                },
                "source_refs": [source(f"knowledge/reading/questions/{task_id}.json", task_id)],
            }
            validate_new_practice(row, lambda ref: document(ref["path"]))


if __name__ == "__main__":
    unittest.main()
