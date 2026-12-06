"""Deterministic rules for the Historia decision game.

No function in this module calls an AI provider or performs network I/O.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import uuid

ROOT = Path(__file__).resolve().parents[1]
CASE_PATH = ROOT / "data" / "decision_case.json"


class DecisionError(ValueError):
    """A player action violates the public game rules."""


def load_case(path: Path = CASE_PATH) -> dict:
    case = json.loads(path.read_text(encoding="utf-8"))
    validate_case(case)
    return case


def validate_case(case: dict) -> None:
    stat_ids = [stat["id"] for stat in case["stats"]]
    if len(stat_ids) != len(set(stat_ids)):
        raise ValueError("Stat IDs must be unique")
    if set(case["initial_state"]) != set(stat_ids):
        raise ValueError("Initial state must match stat definitions")
    if len(case["scenes"]) != 5:
        raise ValueError("The showcase case must contain exactly five scenes")
    for scene in case["scenes"]:
        if len(scene["options"]) != 3:
            raise ValueError(f"{scene['id']} must contain three options")
        if {option["key"] for option in scene["options"]} != {"A", "B", "C"}:
            raise ValueError(f"{scene['id']} option keys must be A, B and C")
        for option in scene["options"]:
            if set(option["delta"]) != set(stat_ids):
                raise ValueError(f"{scene['id']}/{option['key']} has incomplete deltas")
    ending_ids = set(case["endings"])
    for rule in case["rules"]:
        if rule["ending"] not in ending_ids:
            raise ValueError(f"Unknown rule ending: {rule['ending']}")
        if set(rule["when"]) - set(stat_ids):
            raise ValueError(f"Rule references an unknown stat: {rule}")
    if case["default_ending"] not in ending_ids:
        raise ValueError("Unknown default ending")


def new_session(case: dict) -> dict:
    return {
        "session_id": uuid.uuid4().hex,
        "case_version": case["version"],
        "state": deepcopy(case["initial_state"]),
        "step": 0,
        "history": [],
        "finished": False,
    }


def public_scene(scene: dict) -> dict:
    """Remove answer-affecting deltas before sending a scene to the browser."""
    return {
        "id": scene["id"],
        "node_ref": scene["node_ref"],
        "year": scene["year"],
        "era": scene["era"],
        "title": scene["title"],
        "text": scene["text"],
        "source": scene["source"],
        "options": [
            {key: option[key] for key in ("key", "label", "detail")}
            for option in scene["options"]
        ],
    }


def apply_choice(case: dict, session: dict, option_key: str) -> dict:
    if session["finished"]:
        raise DecisionError("本局已经结束，请重新开始。")
    scene = case["scenes"][session["step"]]
    option = next((item for item in scene["options"] if item["key"] == option_key), None)
    if option is None:
        raise DecisionError("选项必须是当前一幕的 A、B 或 C。")
    before = deepcopy(session["state"])
    after = deepcopy(before)
    for stat, delta in option["delta"].items():
        after[stat] = max(0, min(case["max_value"], after[stat] + delta))
    session["state"] = after
    session["step"] += 1
    session["history"].append({
        "scene_id": scene["id"],
        "year": scene["year"],
        "title": scene["title"],
        "option": option_key,
        "label": option["label"],
        "hypothesis": option.get("hypothesis"),
        "delta": deepcopy(option["delta"]),
        "before": before,
        "after": deepcopy(after),
        "source": scene["source"],
    })
    session["finished"] = session["step"] == len(case["scenes"])
    return session


def _matches(state: dict, conditions: dict) -> bool:
    for stat, bounds in conditions.items():
        if "gte" in bounds and state[stat] < bounds["gte"]:
            return False
        if "lte" in bounds and state[stat] > bounds["lte"]:
            return False
    return True


def decide(case: dict, state: dict) -> dict:
    for index, rule in enumerate(case["rules"], start=1):
        if _matches(state, rule["when"]):
            ending = rule["ending"]
            return {
                "ending_id": ending,
                "matched_rule": index,
                "rule_explanation": rule["explanation"],
                **deepcopy(case["endings"][ending]),
            }
    ending = case["default_ending"]
    return {
        "ending_id": ending,
        "matched_rule": None,
        "rule_explanation": "未命中优先规则，进入默认的折中结局。",
        **deepcopy(case["endings"][ending]),
    }


def final_result(case: dict, session: dict) -> dict:
    if not session["finished"]:
        raise DecisionError("五幕选择完成后才能结算。")
    max_total = case["max_value"] * len(case["stats"])
    score = round(sum(session["state"].values()) / max_total * 100)
    hypothesis = next(
        (item.get("hypothesis") for item in reversed(session["history"]) if item.get("hypothesis")),
        None,
    )
    mystery = None
    if "mystery" in case:
        expected = case["mystery"]["answer"]
        mystery = {
            "question": case["mystery"]["question"],
            "hypothesis": hypothesis,
            "correct": hypothesis == expected,
            "explanation": case["mystery"]["explanations"].get(hypothesis, "没有形成可核验的判断。"),
        }
    result = {
        "score": score,
        "score_explanation": f"四维状态总和 ÷ {max_total} × 100；分数只用于本模型内比较。",
        "decision": decide(case, session["state"]),
        "state": deepcopy(session["state"]),
        "path": "".join(item["option"] for item in session["history"]),
        "history": deepcopy(session["history"]),
    }
    if mystery is not None:
        result["mystery"] = mystery
    result["archive"] = {
        "format": "historia-decision-v1",
        "case_id": case["id"],
        "case_version": case["version"],
        "path": result["path"],
        "state": result["state"],
        "score": score,
        "decision": result["decision"],
        "history": result["history"],
        "ai_involved_in_verdict": False,
    }
    if mystery is not None:
        result["archive"]["mystery"] = deepcopy(mystery)
    result["archive"]["replay_fingerprint"] = hashlib.sha256(
        json.dumps(result["archive"], ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return result


def enumerate_paths(case: dict) -> dict:
    """Enumerate all 3^5 paths with the same clamping and ending rules as live play."""
    counts = {ending_id: 0 for ending_id in case["endings"]}
    paths = []

    def walk(scene_index: int, state: dict, letters: list[str], history: list[dict]) -> None:
        if scene_index == len(case["scenes"]):
            decision = decide(case, state)
            counts[decision["ending_id"]] += 1
            paths.append({
                "path": "".join(letters),
                "state": deepcopy(state),
                "ending_id": decision["ending_id"],
                "matched_rule": decision["matched_rule"],
                "score": round(sum(state.values()) / (case["max_value"] * len(case["stats"])) * 100),
                "history": deepcopy(history),
            })
            return
        scene = case["scenes"][scene_index]
        for option in scene["options"]:
            before = deepcopy(state)
            after = deepcopy(state)
            for stat, delta in option["delta"].items():
                after[stat] = max(0, min(case["max_value"], after[stat] + delta))
            history_entry = {
                "scene_id": scene["id"], "year": scene["year"], "title": scene["title"],
                "option": option["key"], "label": option["label"],
                "hypothesis": option.get("hypothesis"),
                "delta": deepcopy(option["delta"]), "before": before, "after": deepcopy(after),
                "source": scene["source"],
            }
            walk(scene_index + 1, after, letters + [option["key"]], history + [history_entry])

    walk(0, deepcopy(case["initial_state"]), [], [])
    if len(paths) != 243:
        raise AssertionError(f"Expected 243 paths, got {len(paths)}")
    return {"total": len(paths), "counts": counts, "paths": paths}
