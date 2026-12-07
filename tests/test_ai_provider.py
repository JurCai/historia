import os
import json
import unittest
from unittest.mock import MagicMock, patch

from app.ai_provider import OfflineProvider, OpenAICompatibleProvider, provider_from_environment, provider_from_settings
from server import configure_ai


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

    def test_openai_environment_uses_openai_key_and_endpoint(self):
        env = {
            "HISTORIA_AI_ENABLED": "1",
            "HISTORIA_PROVIDER": "openai",
            "OPENAI_API_KEY": "openai-test-token",
        }
        with patch.dict(os.environ, env, clear=True):
            provider, status = provider_from_environment()
        self.assertEqual(provider.base_url, "https://api.openai.com/v1")
        self.assertEqual(provider.model, "gpt-4o-mini")
        self.assertEqual(provider.api_key, "openai-test-token")
        self.assertNotIn("openai-test-token", str(status))

    def test_enabling_ai_without_token_fails_clearly(self):
        with patch.dict(os.environ, {"HISTORIA_AI_ENABLED": "1"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "令牌环境变量"):
                provider_from_environment()

    def test_browser_settings_can_switch_back_to_offline(self):
        provider, status = provider_from_settings(enabled=True, api_key="test-token")
        self.assertIsInstance(provider, OpenAICompatibleProvider)
        self.assertTrue(status["enabled"])
        provider, status = provider_from_settings(enabled=False)
        self.assertIsInstance(provider, OfflineProvider)
        self.assertFalse(status["enabled"])

    def test_browser_settings_can_select_chatgpt_api(self):
        provider, status = provider_from_settings(
            enabled=True, api_key="test-token", provider="openai"
        )
        self.assertEqual(provider.base_url, "https://api.openai.com/v1")
        self.assertEqual(provider.model, "gpt-4o-mini")
        self.assertEqual(status["model"], "gpt-4o-mini")

    def test_browser_settings_reject_unknown_provider(self):
        with self.assertRaisesRegex(ValueError, "请选择 DeepSeek 或 ChatGPT"):
            provider_from_settings(enabled=True, api_key="test-token", provider="other")

    def test_runtime_configuration_never_returns_credentials(self):
        try:
            result = configure_ai({"enabled": True, "api_key": "private-test-token"})
            self.assertTrue(result["ai"]["enabled"])
            self.assertNotIn("private-test-token", str(result))
            self.assertNotIn("base_url", result["ai"])
        finally:
            configure_ai({"enabled": False})

    def test_runtime_configuration_rejects_non_boolean_enabled_flag(self):
        with self.assertRaisesRegex(ValueError, "通信状态"):
            configure_ai({"enabled": "false"})

    def test_deepseek_timeline_response_is_parsed(self):
        content = json.dumps({"world_title": "港灯再亮", "downstream": []}, ensure_ascii=False)
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "choices": [{"message": {"content": content}}]
        }).encode("utf-8")
        provider = OpenAICompatibleProvider("deepseek-chat", "https://api.deepseek.com", "test-token")

        with patch("app.ai_provider.request.urlopen", return_value=response) as urlopen:
            result = provider.generate_timeline(system="system prompt", user="user prompt")

        self.assertEqual(result["world_title"], "港灯再亮")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.deepseek.com/chat/completions")
        self.assertEqual(json.loads(request.data)["max_tokens"], 1600)
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")


if __name__ == "__main__":
    unittest.main()
