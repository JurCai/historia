import os
import unittest
from unittest.mock import patch

from app.ai_provider import OfflineProvider, OpenAICompatibleProvider, provider_from_environment


class AIProviderConfigurationTests(unittest.TestCase):
    def test_provider_is_offline_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            provider, status = provider_from_environment()
        self.assertIsInstance(provider, OfflineProvider)
        self.assertEqual(status, {"mode": "offline", "enabled": False, "model": None})

    def test_deepseek_token_stays_in_server_configuration(self):
        env = {
            "HISTORIA_AI_ENABLED": "1",
            "DEEPSEEK_API_KEY": "test-token",
        }
        with patch.dict(os.environ, env, clear=True):
            provider, status = provider_from_environment()
        self.assertIsInstance(provider, OpenAICompatibleProvider)
        self.assertEqual(provider.base_url, "https://api.deepseek.com")
        self.assertEqual(provider.model, "deepseek-chat")
        self.assertEqual(provider.api_key, "test-token")
        self.assertEqual(status, {
            "mode": "openai-compatible", "enabled": True, "model": "deepseek-chat"
        })
        self.assertNotIn("test-token", str(status))
        self.assertNotIn("base_url", status)

    def test_enabling_ai_without_token_fails_clearly(self):
        with patch.dict(os.environ, {"HISTORIA_AI_ENABLED": "1"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "令牌环境变量"):
                provider_from_environment()


if __name__ == "__main__":
    unittest.main()
