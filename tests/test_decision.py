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

    def test_new_session_copies_initial_state(self):
        first = new_session(self.case)
        second = new_session(self.case)
        first["state"]["fleet"] = 99
        self.assertEqual(second["state"]["fleet"], self.case["initial_state"]["fleet"])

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
        for expected in batch["paths"]:
            session = new_session(self.case)
            for key in expected["path"]:
                apply_choice(self.case, session, key)
            actual = final_result(self.case, session)
            self.assertEqual(actual["state"], expected["state"], expected["path"])
            self.assertEqual(actual["decision"]["ending_id"], expected["ending_id"], expected["path"])

    def test_priority_rule_is_deterministic(self):
        state = {"fleet": 0, "finance": 0, "court": 5, "diplomacy": 5}
        result = decide(self.case, state)
        self.assertEqual(result["ending_id"], "bankrupt")
        self.assertEqual(result["matched_rule"], 1)

    def test_final_result_requires_all_five_choices(self):
        session = new_session(self.case)
        with self.assertRaises(DecisionError):
            final_result(self.case, session)


if __name__ == "__main__":
    unittest.main()
