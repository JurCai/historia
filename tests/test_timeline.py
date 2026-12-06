import unittest
from copy import deepcopy

from app.ai_provider import AIUnavailableError, OfflineProvider
from app.timeline import TimelineService, build_prompts, cache_fingerprint, validate_archive


class TimelineReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = TimelineService(OfflineProvider())

    def test_two_archives_are_available(self):
        presets = self.service.presets()
        self.assertEqual(len(presets), 2)
        self.assertEqual({item["world_title"] for item in presets}, {"永航常制", "满剌加常驻舰队"})

    def test_each_archive_matches_current_prompt_and_replays_offline(self):
        for preset in self.service.presets():
            with self.subTest(world=preset["world_title"]):
                result = self.service.replay(preset["node_id"], preset["user_text"])
                self.assertTrue(result["cached"])
                self.assertEqual(len(result["downstream"]), 5)
                self.assertEqual(len(result["audit"]), 6)
                self.assertEqual(len(result["replay_fingerprint"]), 64)
                self.assertTrue(all(item["tag"] in {"推测", "虚构"} for item in result["downstream"]))

    def test_prompt_change_invalidates_cache_identity(self):
        preset = self.service.presets()[0]
        system, user = build_prompts(self.service.timeline, preset["node_id"], preset["user_text"])
        self.assertIsNone(self.service._cached(preset["node_id"], preset["user_text"], system + "changed", user))
        self.assertIsNotNone(self.service._cached(preset["node_id"], preset["user_text"], system, user))

    def test_same_input_has_stable_fingerprint(self):
        preset = self.service.presets()[0]
        system, user = build_prompts(self.service.timeline, preset["node_id"], preset["user_text"])
        first = cache_fingerprint("zhenghe", preset["node_id"], preset["user_text"], system, user)
        second = cache_fingerprint("zhenghe", preset["node_id"], preset["user_text"], system, user)
        self.assertEqual(first, second)

    def test_uncached_input_fails_closed_without_ai(self):
        with self.assertRaises(AIUnavailableError):
            self.service.replay("n1424", "这是一个未命中存档的新输入。")

    def test_empty_input_is_rejected(self):
        with self.assertRaises(ValueError):
            self.service.replay("n1424", "   ")

    def test_risk_audit_flags_specific_quantities(self):
        result = self.service.replay(self.service.presets()[0]["node_id"], self.service.presets()[0]["user_text"])
        flagged = [item for item in result["audit"] if item["warnings"]]
        self.assertTrue(flagged)
        self.assertIn("specific_quantity", {warning["code"] for item in flagged for warning in item["warnings"]})

    def test_structural_validation_rejects_year_mismatch(self):
        preset = self.service.presets()[0]
        result = self.service.replay(preset["node_id"], preset["user_text"])
        broken = deepcopy(result)
        broken["downstream"][0]["year"] = 1999
        with self.assertRaises(ValueError):
            validate_archive(broken, self.service.timeline)


if __name__ == "__main__":
    unittest.main()
