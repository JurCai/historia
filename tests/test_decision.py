import unittest
from copy import deepcopy

from app.decision import (
    DecisionError, apply_choice, decide, enumerate_paths, final_result,
    load_case, new_session, public_scene,
)


class DecisionEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = load_case()

    def test_public_scene_does_not_leak_deltas(self):
        scene = public_scene(self.case["scenes"][0])
        self.assertNotIn("delta", scene["options"][0])
        self.assertEqual(len(scene["options"]), 3)

    def test_public_final_scene_does_not_leak_hypothesis_ids_or_answer(self):
        scene = public_scene(self.case["scenes"][-1])
        self.assertNotIn("hypothesis", scene["options"][0])
        self.assertNotIn("answer", scene)

    def test_public_session_history_does_not_leak_deltas(self):
        from server import public_history

        history = [{"option": "A", "delta": {"fuel": -2}, "before": {"fuel": 5}, "after": {"fuel": 3}, "hypothesis": "secret"}]
        self.assertEqual(public_history(history), [{"option": "A"}])

    def test_new_session_copies_initial_state(self):
        first = new_session(self.case)
        second = new_session(self.case)
        first["state"]["crew"] = 99
        self.assertEqual(second["state"]["crew"], self.case["initial_state"]["crew"])

    def test_invalid_option_is_rejected_without_state_change(self):
        session = new_session(self.case)
        original = deepcopy(session)
        with self.assertRaises(DecisionError):
            apply_choice(self.case, session, "Z")
        self.assertEqual(session, original)

    def test_full_five_scene_run_matches_enumeration(self):
        session = new_session(self.case)
        for _ in range(5):
            apply_choice(self.case, session, "A")
        result = final_result(self.case, session)
        enumerated = enumerate_paths(self.case)
        match = next(item for item in enumerated["paths"] if item["path"] == "AAAAA")
        self.assertEqual(result["state"], match["state"])
        self.assertEqual(result["decision"]["ending_id"], match["ending_id"])
        self.assertFalse(result["archive"]["ai_involved_in_verdict"])
        self.assertEqual(len(result["archive"]["replay_fingerprint"]), 64)

    def test_all_243_live_paths_match_batch_engine(self):
        batch = enumerate_paths(self.case)
        self.assertEqual(batch["total"], 243)
        self.assertTrue(all(count > 0 for count in batch["counts"].values()))
        for expected in batch["paths"]:
            session = new_session(self.case)
            for key in expected["path"]:
                apply_choice(self.case, session, key)
            actual = final_result(self.case, session)
            self.assertEqual(actual["state"], expected["state"], expected["path"])
            self.assertEqual(actual["decision"]["ending_id"], expected["ending_id"], expected["path"])

    def test_priority_rule_is_deterministic(self):
        state = {"crew": 5, "fuel": 0, "trust": 5, "clue": 5}
        result = decide(self.case, state)
        self.assertEqual(result["ending_id"], "fuel_empty")
        self.assertEqual(result["matched_rule"], 1)

    def test_final_result_requires_all_five_choices(self):
        session = new_session(self.case)
        with self.assertRaises(DecisionError):
            final_result(self.case, session)

    def test_deduction_verdict_is_deterministic_and_explained(self):
        correct = new_session(self.case)
        for key in "AAAAB":
            apply_choice(self.case, correct, key)
        correct_result = final_result(self.case, correct)
        self.assertTrue(correct_result["mystery"]["correct"])
        self.assertIn("本地维护记录", correct_result["mystery"]["explanation"])
        self.assertFalse(correct_result["archive"]["ai_involved_in_verdict"])

        incorrect = new_session(self.case)
        for key in "AAAAA":
            apply_choice(self.case, incorrect, key)
        incorrect_result = final_result(self.case, incorrect)
        self.assertFalse(incorrect_result["mystery"]["correct"])
        self.assertIn("接收校验包", incorrect_result["mystery"]["explanation"])


if __name__ == "__main__":
    unittest.main()
