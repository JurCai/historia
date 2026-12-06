"""One-command offline verification and optional JSON report export."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ai_provider import AIUnavailableError, OfflineProvider  # noqa: E402
from app.decision import enumerate_paths, load_case  # noqa: E402
from app.timeline import TimelineService  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="Write a machine-readable verification report")
    args = parser.parse_args()

    case = load_case()
    decision = enumerate_paths(case)
    timeline = TimelineService(OfflineProvider())
    replays = []
    for preset in timeline.presets():
        result = timeline.replay(preset["node_id"], preset["user_text"])
        replays.append({
            "world_title": result["world_title"], "cached": result["cached"],
            "events": len(result["downstream"]),
            "warnings": sum(bool(item["warnings"]) for item in result["audit"]),
            "fingerprint": result["replay_fingerprint"],
        })
    try:
        timeline.replay("log-02", "未命中存档的自动测试输入")
    except AIUnavailableError:
        fail_closed = True
    else:
        fail_closed = False

    report = {
        "project": "Tidebound Protocol", "case_id": case["id"], "case_version": case["version"],
        "decision": decision, "timeline_replays": replays,
        "uncached_input_fails_closed": fail_closed,
    }
    assert decision["total"] == 243
    assert len(replays) == 2 and all(item["cached"] for item in replays)
    assert fail_closed

    print("Tidebound Protocol offline verification")
    print(f"Decision paths: {decision['total']}")
    for ending, count in decision["counts"].items():
        title = case["endings"][ending]["title"]
        print(f"  {ending:<12} {count:>3}  {count / 243 * 100:>6.2f}%  {title}")
    for replay in replays:
        print(f"  archive={replay['world_title']} cached={replay['cached']} events={replay['events']} flagged={replay['warnings']}/{len(timeline.timeline['nodes']) - 1}")
    print(f"Uncached input fails closed: {fail_closed}")
    print("PASS: all offline verification checks passed")

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Report written: {args.output}")


if __name__ == "__main__":
    main()
