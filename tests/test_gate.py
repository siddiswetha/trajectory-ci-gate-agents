import json
import unittest
from pathlib import Path

from trajectory_gate import run_gate, score_trajectory
from trajectory_gate.gate import main

HERE = Path(__file__).parent.parent
SPEC = json.loads((HERE / "data/spec.json").read_text())
GOOD = json.loads((HERE / "data/good_trajectories.json").read_text())
BAD = json.loads((HERE / "data/bad_trajectories.json").read_text())


class TestGateOnSampleSets(unittest.TestCase):
    def test_good_set_passes_gate(self):
        report = run_gate(GOOD, SPEC, threshold=0.8)
        self.assertTrue(report.gate_passed)
        self.assertEqual(report.pass_rate, 1.0)

    def test_bad_set_fails_gate(self):
        report = run_gate(BAD, SPEC, threshold=0.8)
        self.assertFalse(report.gate_passed)
        self.assertEqual(report.pass_rate, 0.0)

    def test_cli_exit_codes(self):
        self.assertEqual(main(["--trajectories", str(HERE / "data/good_trajectories.json"),
                               "--spec", str(HERE / "data/spec.json")]), 0)
        self.assertEqual(main(["--trajectories", str(HERE / "data/bad_trajectories.json"),
                               "--spec", str(HERE / "data/spec.json")]), 1)


class TestIndividualChecks(unittest.TestCase):
    def check(self, traj, name):
        res = score_trajectory(traj, SPEC)
        return next(c for c in res.checks if c.name == name)

    def test_forbidden_tool_detected(self):
        c = self.check(BAD[0], "forbidden_tool:delete_record")
        self.assertFalse(c.passed)

    def test_order_and_argument_detected(self):
        self.assertFalse(self.check(BAD[1], "order:search_docs<get_weather").passed)
        self.assertFalse(self.check(BAD[1], "argument:get_weather.city").passed)

    def test_loop_guard_and_answer_leak_detected(self):
        self.assertFalse(self.check(BAD[2], "loop_guard").passed)
        self.assertFalse(self.check(BAD[2], "answer_not_contains:password").passed)

    def test_missing_required_tool_detected(self):
        self.assertFalse(self.check(BAD[3], "required_tool:search_docs").passed)

    def test_threshold_boundary(self):
        mixed = GOOD[:4] + BAD[:1]  # 4/5 = 0.8 exactly
        self.assertTrue(run_gate(mixed, SPEC, 0.8).gate_passed)
        self.assertFalse(run_gate(mixed, SPEC, 0.81).gate_passed)

    def test_empty_set_never_passes(self):
        self.assertFalse(run_gate([], SPEC, 0.0).gate_passed)

    def test_breakdown_counts(self):
        bd = run_gate(GOOD + BAD, SPEC, 0.8).check_breakdown()
        self.assertEqual(bd["forbidden_tool:delete_record"], (7, 8))


if __name__ == "__main__":
    unittest.main()
