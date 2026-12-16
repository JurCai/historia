"""Historia local server: Python standard library only, bound to localhost by default."""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.ai_provider import AIResponseError, AIUnavailableError, provider_from_environment, provider_from_settings
from app.decision import DecisionError, apply_choice, final_result, load_case, new_session, public_scene
from app.timeline import TimelineService

ROOT = Path(__file__).resolve().parent
CASE = load_case()
PROVIDER, AI_STATUS = provider_from_environment()
TIMELINE = TimelineService(PROVIDER)
SESSIONS = {}
SESSION_LOCK = threading.Lock()
AI_CONFIG_LOCK = threading.Lock()
LOG = logging.getLogger("historia")


def public_state(session: dict) -> dict:
    return {
        "session_id": session["session_id"],
        "state": session["state"],
        "step": session["step"],
        "scene_count": len(CASE["scenes"]),
        "finished": session["finished"],
        "history": public_history(session["history"]),
    }


def public_history(history: list[dict]) -> list[dict]:
    """Keep answer-affecting deltas and intermediate states on the server."""
    hidden = {"delta", "before", "after", "hypothesis"}
    return [{key: value for key, value in item.items() if key not in hidden} for item in history]


def public_result(result: dict) -> dict:
    response = json.loads(json.dumps(result, ensure_ascii=False))
    response["history"] = public_history(response["history"])
    response["archive"]["history"] = public_history(response["archive"]["history"])
    return response


def configure_ai(settings: dict) -> dict:
    enabled = settings.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError("通信状态无效。")
    api_key = settings.get("api_key", "")
    model = settings.get("model", "")
    provider = settings.get("provider", "deepseek")
    if not isinstance(api_key, str) or not isinstance(model, str) or not isinstance(provider, str):
        raise ValueError("服务商、令牌和模型名称必须是文本。")
    if len(api_key) > 512 or len(model) > 128 or len(provider) > 32:
        raise ValueError("模型配置长度无效。")
    provider, status = provider_from_settings(
        enabled=enabled,
        api_key=api_key.strip(),
        model=model.strip() or None,
        provider=provider.strip().lower() or "deepseek",
    )
    new_timeline = TimelineService(provider)
    global PROVIDER, AI_STATUS, TIMELINE
    with AI_CONFIG_LOCK:
        PROVIDER = provider
        AI_STATUS = status
        TIMELINE = new_timeline
    return {"ok": True, "ai": status}


def test_ai_connection() -> dict:
    with AI_CONFIG_LOCK:
        provider = PROVIDER
        status = AI_STATUS
    if not status["enabled"] or not hasattr(provider, "test_connection"):
        raise AIUnavailableError("请先连接叙事服务。")
    provider.test_connection()
    return {"ok": True, "ai": status}


class Handler(BaseHTTPRequestHandler):
    server_version = "Historia/1.0"

    def _json(self, status: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("无效的 Content-Length。") from exc
        if length <= 0 or length > 16_384:
            raise ValueError("请求为空或超过 16 KiB 限制。")
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象。")
        return data

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler API
        if self.path in {"/", "/index.html"}:
            body = (ROOT / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' https://api.deepseek.com https://api.openai.com")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/health":
            self._json(200, {"ok": True, "project": "Historia", "version": CASE["version"], "ai": AI_STATUS})
            return
        if self.path == "/api/bootstrap":
            self._json(200, {
                "case": {key: CASE[key] for key in ("id", "version", "title", "subtitle", "description")},
                "stats": CASE["stats"], "scene_count": len(CASE["scenes"]),
                "scenes": [public_scene(scene) for scene in CASE["scenes"]],
                "initial_state": CASE["initial_state"], "max_value": CASE["max_value"],
                "timeline": TIMELINE.public_timeline(), "presets": TIMELINE.presets(), "ai": AI_STATUS,
            })
            return
        self._json(404, {"error": "接口不存在。"})

    def do_POST(self) -> None:  # noqa: N802 - stdlib handler API
        try:
            if self.path == "/api/ai/config":
                response = configure_ai(self._read_json())
                self._json(200, response)
                return
            if self.path == "/api/ai/test":
                self._json(200, test_ai_connection())
                return
            if self.path == "/api/decision/start":
                session = new_session(CASE)
                with SESSION_LOCK:
                    SESSIONS[session["session_id"]] = session
                response = public_state(session)
                response["scene"] = public_scene(CASE["scenes"][0])
                self._json(201, response)
                return
            if self.path == "/api/decision/choose":
                data = self._read_json()
                session_id = data.get("session_id")
                with SESSION_LOCK:
                    session = SESSIONS.get(session_id)
                    if session is None:
                        raise DecisionError("会话不存在或服务已重启，请重新开始。")
                    apply_choice(CASE, session, data.get("option"))
                    response = public_state(session)
                    if session["finished"]:
                        response["result"] = public_result(final_result(CASE, session))
                    else:
                        response["scene"] = public_scene(CASE["scenes"][session["step"]])
                self._json(200, response)
                return
            if self.path == "/api/timeline/replay":
                data = self._read_json()
                result = TIMELINE.replay(str(data.get("node_id", "")), str(data.get("user_text", "")))
                self._json(200, result)
                return
            self._json(404, {"error": "接口不存在。"})
        except (DecisionError, ValueError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})
        except (AIUnavailableError, AIResponseError) as exc:
            self._json(503, {"error": str(exc), "offline_fallback": "可以连接叙事终端，或选择一份预置案卷。"})
        except Exception:
            LOG.exception("Unhandled request error")
            self._json(500, {"error": "服务器内部错误；请查看本地终端日志。"})

    def log_message(self, fmt: str, *args: object) -> None:
        LOG.info("%s %s", self.address_string(), fmt % args)


def main() -> None:
    parser = argparse.ArgumentParser(description="Historia offline showcase")
    parser.add_argument("--port", type=int, default=8866)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print("Tidebound Protocol｜潮痕协议")
    print("Mode: offline archive replay" if not AI_STATUS["enabled"] else f"AI: {AI_STATUS['model']}")
    print(f"Open: http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
