import json
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import unittest

from app.decision import load_case
from tools.compare_experiment import ExperimentError, compare_experiment


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "compare_experiment.py"


class ParameterExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = load_case()

    def test_normal_comparison_has_243_paths_and_changes_only_requested_parameter(self):
        original = deepcopy(self.case)
        report = compare_experiment(self.case, "c05", "B", "fuel", -3)
        self.assertEqual(report["baseline"]["total"], 243)
        self.assertEqual(report["experiment_result"]["total"], 243)
        self.assertEqual(report["experiment"]["original_delta"], 1)
        self.assertEqual(report["experiment"]["experiment_delta"], -2)
        self.assertEqual(self.case, original)

    def test_invalid_scene_is_rejected(self):
        with self.assertRaisesRegex(ExperimentError, "未知场景"):
            compare_experiment(self.case, "c99", "B", "fuel", -3)

    def test_invalid_option_is_rejected(self):
        with self.assertRaisesRegex(ExperimentError, "不存在选项"):
            compare_experiment(self.case, "c05", "Z", "fuel", -3)

    def test_invalid_stat_is_rejected(self):
        with self.assertRaisesRegex(ExperimentError, "未知状态"):
            compare_experiment(self.case, "c05", "B", "unknown", -3)

    def test_value_must_be_integer(self):
        with self.assertRaisesRegex(ExperimentError, "必须是整数"):
            compare_experiment(self.case, "c05", "B", "fuel", "-3")

    def test_output_json_is_structured_and_cli_rejects_bad_value(self):
        output = ROOT / "tests" / "experiment-test-output.json"
        try:
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "--scene", "c05", "--option", "B",
                 "--stat", "fuel", "--value", "-3", "--output", str(output)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["changed_path_count"], len(report["changed_paths"]))
            self.assertEqual(report["experiment_result"]["total"], 243)

            bad = subprocess.run(
                [sys.executable, str(SCRIPT), "--scene", "c05", "--option", "B",
                 "--stat", "fuel", "--value", "not-an-integer"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("invalid int value", bad.stderr)
        finally:
            output.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
