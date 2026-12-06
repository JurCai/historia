"""Compare one in-memory decision parameter change with the baseline case."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.decision import enumerate_paths, load_case  # noqa: E402


class ExperimentError(ValueError):
    """A requested experiment parameter is not valid for the case."""


def _find_scene(case: dict, scene_id: str) -> dict:
    for scene in case["scenes"]:
        if scene["id"] == scene_id:
            return scene
    raise ExperimentError(f"未知场景: {scene_id}")


def _find_option(scene: dict, option_key: str) -> dict:
    for option in scene["options"]:
        if option["key"] == option_key:
            return option
    raise ExperimentError(f"场景 {scene['id']} 不存在选项: {option_key}")


def compare_experiment(case: dict, scene_id: str, option_key: str, stat: str, value: int) -> dict:
    """Return a report for changing one option delta without mutating ``case``."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise ExperimentError("value 必须是整数")

    scene = _find_scene(case, scene_id)
    option = _find_option(scene, option_key)
    stat_ids = {item["id"] for item in case["stats"]}
    if stat not in stat_ids:
        raise ExperimentError(f"未知状态: {stat}")

    experiment_case = deepcopy(case)
    experiment_scene = _find_scene(experiment_case, scene_id)
    experiment_option = _find_option(experiment_scene, option_key)
    original_delta = experiment_option["delta"][stat]
    experiment_option["delta"][stat] = original_delta + value

    baseline = enumerate_paths(case)
    experiment = enumerate_paths(experiment_case)
    if baseline["total"] != 243 or experiment["total"] != 243:
        raise AssertionError("实验必须同时枚举出 243 条路径")

    count_differences = {}
    for ending_id in case["endings"]:
        baseline_count = baseline["counts"].get(ending_id, 0)
        experiment_count = experiment["counts"].get(ending_id, 0)
        count_differences[ending_id] = {
            "baseline": baseline_count,
            "experiment": experiment_count,
            "difference": experiment_count - baseline_count,
        }

    experiment_by_path = {item["path"]: item for item in experiment["paths"]}
    changed_paths = []
    for baseline_path in baseline["paths"]:
        experiment_path = experiment_by_path[baseline_path["path"]]
        state_changed = baseline_path["state"] != experiment_path["state"]
        ending_changed = baseline_path["ending_id"] != experiment_path["ending_id"]
        if state_changed or ending_changed:
            changed_paths.append({
                "path": baseline_path["path"],
                "ending_changed": ending_changed,
                "state_changed": state_changed,
                "baseline": {
                    "ending_id": baseline_path["ending_id"],
                    "state": baseline_path["state"],
                },
                "experiment": {
                    "ending_id": experiment_path["ending_id"],
                    "state": experiment_path["state"],
                },
            })

    return {
        "project": "Tidebound Protocol",
        "case_id": case["id"],
        "case_version": case["version"],
        "experiment": {
            "scene": scene_id,
            "option": option_key,
            "stat": stat,
            "value": value,
            "original_delta": original_delta,
            "experiment_delta": original_delta + value,
        },
        "baseline": {
            "total": baseline["total"],
            "counts": baseline["counts"],
        },
        "experiment_result": {
            "total": experiment["total"],
            "counts": experiment["counts"],
        },
        "count_differences": count_differences,
        "changed_paths": changed_paths,
        "changed_path_count": len(changed_paths),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compare one Tidebound option parameter in memory")
    parser.add_argument("--scene", required=True, help="Scene ID, for example c05")
    parser.add_argument("--option", required=True, help="Option key A, B or C")
    parser.add_argument("--stat", required=True, help="State ID, for example fuel")
    parser.add_argument("--value", required=True, type=int, help="Integer delta adjustment")
    parser.add_argument("--output", type=Path, help="Write the structured JSON report")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        case = load_case()
        report = compare_experiment(case, args.scene, args.option, args.stat, args.value)
    except (ExperimentError, KeyError) as exc:
        parser.error(str(exc))

    print("Tidebound Protocol parameter experiment")
    print(f"Change: {args.scene}/{args.option} {args.stat} {args.value:+d}")
    print(f"Baseline paths: {report['baseline']['total']}")
    print(f"Experiment paths: {report['experiment_result']['total']}")
    print("Ending counts (baseline -> experiment, difference):")
    for ending_id, counts in report["count_differences"].items():
        print(f"  {ending_id:<12} {counts['baseline']:>3} -> {counts['experiment']:>3} ({counts['difference']:+d})")
    print(f"Changed paths: {report['changed_path_count']}")
    for changed in report["changed_paths"]:
        baseline_ending = changed["baseline"]["ending_id"]
        experiment_ending = changed["experiment"]["ending_id"]
        print(
            f"  {changed['path']}: ending {baseline_ending}->{experiment_ending}; "
            f"state_changed={changed['state_changed']}"
        )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Report written: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
