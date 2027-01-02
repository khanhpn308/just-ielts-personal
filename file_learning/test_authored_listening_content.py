"""Regression checks for the authored transcript-only Listening unit."""

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
LISTENING = ROOT / "knowledge" / "listening"


class AuthoredListeningContentTests(unittest.TestCase):
    def test_ls_auth_002_is_explicitly_transcript_only_and_aligned(self):
        unit = json.loads(
            (LISTENING / "units" / "LS-AUTH-002.json").read_text(encoding="utf-8")
        )
        transcript = json.loads(
            (LISTENING / "transcripts" / "TRANSCRIPT-LS-AUTH-002.json").read_text(
                encoding="utf-8"
            )
        )
        question_set = json.loads(
            (LISTENING / "questions" / "QSET-LS-AUTH-002.json").read_text(
                encoding="utf-8"
            )
        )
        answer_key = json.loads(
            (LISTENING / "answer_keys" / "ANS-LS-AUTH-002.json").read_text(
                encoding="utf-8"
            )
        )

        self.assertEqual(unit["transcript_id"], transcript["transcript_id"])
        self.assertEqual(unit["audio_status"], "not_available")
        self.assertEqual(unit["scoring_status"], "not_scoreable_as_listening")
        self.assertEqual(transcript["audio_status"], "not_available")

        questions = [
            question
            for group in question_set["question_groups"]
            for question in group["questions"]
        ]
        question_ids = {question["question_id"] for question in questions}
        self.assertEqual(len(questions), 10)
        self.assertEqual(question_ids, set(answer_key["answers"]))

        turn_ids = {turn["turn_id"] for turn in transcript["turns"]}
        self.assertTrue(turn_ids)
        for answer in answer_key["answers"].values():
            self.assertIn(answer["evidence_turn_id"], turn_ids)
            self.assertIn(answer["target_value"], answer["accepted_answers"])
            quote = answer.get("verbatim_quote")
            if quote:
                turn_text = " ".join(
                    turn["text"] for turn in transcript["turns"]
                    if turn["turn_id"] == answer["evidence_turn_id"]
                )
                self.assertIn(quote, turn_text)


if __name__ == "__main__":
    unittest.main()
