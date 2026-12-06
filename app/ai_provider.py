"""AI provider boundary for Historia.

OfflineProvider is the default. OpenAICompatibleProvider is intentionally opt-in and
has not been certified against a particular third-party deployment.
"""
from __future__ import annotations

import json
import os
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
            "当前为离线模式：没有命中存档，且未启用 AI。可改用页面提供的两条存档原话。"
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
        except (error.URLError, TimeoutError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise AIResponseError(f"AI 服务调用或 JSON 解析失败：{exc}") from exc
        if not isinstance(parsed, dict) or not isinstance(parsed.get("downstream"), list):
            raise AIResponseError("AI 响应缺少 downstream 数组，已拒绝将结果展示为有效推演。")
        return parsed


def provider_from_environment() -> tuple[OfflineProvider | OpenAICompatibleProvider, dict]:
    enabled = os.getenv("HISTORIA_AI_ENABLED", "0") == "1"
    if not enabled:
        return OfflineProvider(), {"mode": "offline", "enabled": False, "model": None}
    provider = OpenAICompatibleProvider(
        model=os.getenv("HISTORIA_MODEL") or os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        base_url=os.getenv("HISTORIA_BASE_URL") or os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        api_key=os.getenv("HISTORIA_API_KEY") or os.getenv("DEEPSEEK_API_KEY", ""),
    )
    # Never return the API key or base URL to the browser.
    return provider, {"mode": provider.name, "enabled": True, "model": provider.model}
