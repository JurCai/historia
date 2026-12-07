"""AI provider boundary for Historia.

OfflineProvider is the default. OpenAICompatibleProvider is intentionally opt-in and
has not been certified against a particular third-party deployment.
"""
from __future__ import annotations

import json
import os
from urllib.error import HTTPError
from urllib import error, request


class AIUnavailableError(RuntimeError):
    pass


class AIResponseError(RuntimeError):
    pass


class OfflineProvider:
    name = "offline"
    model = None

    def generate_timeline(self, *, system: str, user: str) -> dict:
        raise AIUnavailableError(
            "这条改写还没有对应案卷。连接叙事终端后，可以继续生成。"
        )


class OpenAICompatibleProvider:
    name = "openai-compatible"

    def __init__(self, model: str, base_url: str, api_key: str, timeout: int = 90):
        if not model or not base_url or not api_key:
            raise AIUnavailableError("启用 AI 前必须配置模型、API 根地址和令牌环境变量。")
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def generate_timeline(self, *, system: str, user: str) -> dict:
        payload = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.3,
            "max_tokens": 1600,
            "response_format": {"type": "json_object"},
        }, ensure_ascii=False).encode("utf-8")
        req = request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
            content = body["choices"][0]["message"]["content"]
            parsed = json.loads(content)
        except HTTPError as exc:
            detail = self._http_error_detail(exc)
            raise AIResponseError(f"DeepSeek 返回 HTTP {exc.code}：{detail}") from exc
        except (error.URLError, TimeoutError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise AIResponseError(f"DeepSeek 请求失败或返回格式不正确：{exc}") from exc
        if not isinstance(parsed, dict) or not isinstance(parsed.get("downstream"), list):
            raise AIResponseError("这次没有整理出完整案卷，请稍后再试。")
        return parsed

    def test_connection(self) -> None:
        payload = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": "Reply with OK only."}],
            "max_tokens": 4,
            "temperature": 0,
        }).encode("utf-8")
        req = request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=30) as response:
                body = json.loads(response.read().decode("utf-8"))
            content = body["choices"][0]["message"]["content"]
        except HTTPError as exc:
            detail = self._http_error_detail(exc)
            raise AIResponseError(f"DeepSeek 返回 HTTP {exc.code}：{detail}") from exc
        except (error.URLError, TimeoutError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise AIResponseError(f"DeepSeek 连通性测试失败：{exc}") from exc
        if not isinstance(content, str) or not content.strip():
            raise AIResponseError("DeepSeek 已响应，但没有返回文本。")

    @staticmethod
    def _http_error_detail(exc: HTTPError) -> str:
        try:
            body = json.loads(exc.read().decode("utf-8"))
            message = body.get("error", {}).get("message")
            if isinstance(message, str) and message.strip():
                return message.strip()[:400]
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            pass
        return exc.reason or "请求未成功"


def provider_from_settings(
    *, enabled: bool, api_key: str = "", model: str = "deepseek-chat",
    base_url: str = "https://api.deepseek.com",
) -> tuple[OfflineProvider | OpenAICompatibleProvider, dict]:
    if not enabled:
        return OfflineProvider(), {"mode": "offline", "enabled": False, "model": None}
    provider = OpenAICompatibleProvider(model=model, base_url=base_url, api_key=api_key)
    return provider, {"mode": provider.name, "enabled": True, "model": provider.model}


def provider_from_environment() -> tuple[OfflineProvider | OpenAICompatibleProvider, dict]:
    enabled = os.getenv("HISTORIA_AI_ENABLED", "0") == "1"
    if not enabled:
        return OfflineProvider(), {"mode": "offline", "enabled": False, "model": None}
    return provider_from_settings(
        enabled=True,
        model=os.getenv("HISTORIA_MODEL") or os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        base_url=os.getenv("HISTORIA_BASE_URL") or os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        api_key=os.getenv("HISTORIA_API_KEY") or os.getenv("DEEPSEEK_API_KEY", ""),
    )
