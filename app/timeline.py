"""Timeline replay, provenance, structural validation and deterministic risk flags."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

from app.ai_provider import AIUnavailableError

ROOT = Path(__file__).resolve().parents[1]
TIMELINE_PATH = ROOT / "data" / "timeline.json"
RUNS_DIR = ROOT / "runs"
PROMPT_DIR = ROOT / "prompts"

NUMBER_CLAIM = re.compile(r"(?:[0-9]+|[零〇一二三四五六七八九十百千万亿]+)(?:余|多)?(?:座|艘|人|名|位|次|台|公里|分钟|小时)")
SPECIFIC_CLAIM = re.compile(r"(?:序列号|设备编号|协议编号|校验码)\s*[:：]?\s*[A-Z0-9-]{3,}")


def load_prompt(name: str) -> str:
    text = (PROMPT_DIR / name).read_text(encoding="utf-8")
    return "".join(line for line in text.splitlines(keepends=True) if not line.startswith("##"))


def render_prompt(name: str, **values: object) -> str:
    text = load_prompt(name)
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def _fmt_node(node: dict) -> str:
    return f"{node['year']}（{node['era']}）{node['title']}：{node['fact']}"


def build_prompts(timeline: dict, node_id: str, user_text: str) -> tuple[str, str]:
    nodes = timeline["nodes"]
    index = next((i for i, node in enumerate(nodes) if node["id"] == node_id), None)
    if index is None:
        raise ValueError("未知的时间线节点。")
    if index == len(nodes) - 1:
        raise ValueError("最后一个真实节点之后没有本存档覆盖的推演节点。")
    before = "\n".join("  " + _fmt_node(node) for node in nodes[:index])
    after = "\n".join("  " + _fmt_node(node) for node in nodes[index + 1:])
    laws = "\n".join(f"{i}. {law['name']}：{law['text']}" for i, law in enumerate(timeline["laws"], 1))
    system = render_prompt(
        "reason_system.txt", iron_law=load_prompt("iron_law.txt"), laws=laws
    )
    user = render_prompt(
        "reason_user.txt",
        title=timeline["title"], span=timeline["span"], before=before,
        target=_fmt_node(nodes[index]), after=after, user_text=user_text,
        json_rule=load_prompt("json_rule.txt"),
    )
    return system, user


def cache_fingerprint(timeline_id: str, node_id: str, user_text: str, system: str, user: str) -> str:
    payload = json.dumps(
        [timeline_id, node_id, user_text, system, user], ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def audit_text(text: str) -> list[dict]:
    warnings = []
    numbers = NUMBER_CLAIM.findall(text)
    if numbers:
        warnings.append({
            "code": "specific_quantity",
            "message": "含精确数值表达（" + "、".join(numbers[:4]) + "），需要回到案卷与设备记录核对。",
        })
    if SPECIFIC_CLAIM.search(text):
        warnings.append({
            "code": "specific_identifier",
            "message": "含具体设备编号或协议标识，需要与原始记录比对。",
        })
    return warnings


def validate_archive(archive: dict, timeline: dict) -> None:
    node_id = archive["node_id"]
    nodes = timeline["nodes"]
    index = next(i for i, node in enumerate(nodes) if node["id"] == node_id)
    expected = nodes[index + 1:]
    downstream = archive.get("downstream")
    if not isinstance(downstream, list) or len(downstream) != len(expected):
        raise ValueError("推演存档的后续节点数量与真实时间线不一致。")
    for generated, real in zip(downstream, expected):
        if generated.get("year") != real["year"] or generated.get("ref") != real["id"]:
            raise ValueError("推演存档的年份或节点引用发生错位。")
        if generated.get("tag") not in {"推测", "虚构"}:
            raise ValueError("AI 推演必须标记为推测或虚构。")
    if archive.get("divergence", {}).get("tag") not in {"推测", "虚构"}:
        raise ValueError("改写点必须标记为推测或虚构。")


class TimelineService:
    def __init__(self, provider):
        self.timeline = json.loads(TIMELINE_PATH.read_text(encoding="utf-8"))
        self.provider = provider
        self.archives = []
        for path in sorted(RUNS_DIR.glob("*.json")):
            archive = json.loads(path.read_text(encoding="utf-8"))
            validate_archive(archive, self.timeline)
            archive["_archive_file"] = path.name
            self.archives.append(archive)

    def public_timeline(self) -> dict:
        return deepcopy(self.timeline)

    def presets(self) -> list[dict]:
        return [
            {
                "archive_id": archive["_archive_file"],
                "node_id": archive["node_id"],
                "user_text": archive["user_text"],
                "world_title": archive["world_title"],
            }
            for archive in self.archives
        ]

    def _cached(self, node_id: str, user_text: str, system: str, user: str) -> dict | None:
        for original in self.archives:
            if original["node_id"] != node_id or original["user_text"] != user_text:
                continue
            # Prompt equality is part of cache identity. Editing a prompt or timeline
            # invalidates the old archive rather than silently relabelling its output.
            if original["prompt"] != {"system": system, "user": user}:
                continue
            archive = deepcopy(original)
            archive.pop("_archive_file", None)
            archive["cached"] = True
            return archive
        return None

    def replay(self, node_id: str, user_text: str) -> dict:
        user_text = user_text.strip()
        if not user_text:
            raise ValueError("改写内容不能为空。")
        system, user = build_prompts(self.timeline, node_id, user_text)
        archive = self._cached(node_id, user_text, system, user)
        if archive is None:
            generated = self.provider.generate_timeline(system=system, user=user)
            archive = self._archive_generated(node_id, user_text, system, user, generated)
        validate_archive(archive, self.timeline)
        archive["audit"] = self.audit(archive)
        archive["replay_fingerprint"] = cache_fingerprint(
            archive["timeline_id"], node_id, user_text, system, user
        )
        if archive.get("model") == "offline-authored-demo":
            archive["provenance_note"] = (
                "这是项目内预置的离线演示文本，不是运行时模型生成，也不是现实世界事实。"
                "风险标记由确定性文本规则产生，只能提示需要人工核对案卷。"
            )
        else:
            archive["provenance_note"] = (
                "这是原创虚构设定中的模型推演档案，不是现实世界事实。风险标记由确定性文本规则产生，"
                "只能提示需要人工核对案卷，不能自动证明推演成立。"
            )
        return archive

    def _archive_generated(self, node_id: str, user_text: str, system: str, user: str, generated: dict) -> dict:
        nodes = self.timeline["nodes"]
        index = next(i for i, node in enumerate(nodes) if node["id"] == node_id)
        target = nodes[index]
        divergence = deepcopy(generated.get("divergence") or {})
        divergence.update({
            "id": f"d_{node_id}", "ref": node_id, "year": target["year"], "era": target["era"],
            "real_title": target["title"], "real_fact": target["fact"],
            "delta": divergence.get("delta") or divergence.get("cost") or "未提供代价说明",
            "tag": divergence.get("tag", "推测"),
        })
        downstream = []
        for source, real in zip(generated.get("downstream", []), nodes[index + 1:]):
            item = deepcopy(source)
            item.update({
                "id": f"d_{real['id']}", "ref": real["id"], "year": real["year"], "era": real["era"],
                "real_title": real["title"], "real_fact": real["fact"], "tag": item.get("tag", "推测"),
            })
            downstream.append(item)
        return {
            "timeline_id": self.timeline["id"], "node_id": node_id, "user_text": user_text,
            "target_year": target["year"], "target_title": target["title"],
            "world_title": generated.get("world_title", "未命名世界线"),
            "divergence": divergence, "downstream": downstream,
            "ending": generated.get("ending", ""), "notes": generated.get("notes", ""),
            "model": self.provider.model, "seconds": None, "usage": {},
            "prompt": {"system": system, "user": user},
            "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
            "cached": False, "enriched": [], "calibration": None,
        }

    @staticmethod
    def audit(archive: dict) -> list[dict]:
        results = []
        for event in [archive["divergence"], *archive["downstream"]]:
            warnings = audit_text(event.get("text", ""))
            results.append({
                "ref": event["ref"], "year": event["year"], "title": event["title"],
                "tag": event["tag"], "warnings": warnings,
            })
        return results
