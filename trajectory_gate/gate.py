"""Trajectory CI gate for agents (stdlib only, synthetic/personal project).

Scores recorded agent trajectories (JSON traces of tool calls + final
answer) against a spec of expected / forbidden actions, argument
constraints, ordering constraints and answer checks. A pass-rate
threshold turns the score into a CI gate: exit code 0 = pass,
exit code 1 = gate failed (so CI blocks the merge).

No LLM is used: every check is deterministic and inspectable.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class TrajectoryResult:
    traj_id: str
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    @property
    def score(self) -> float:
        return (sum(c.passed for c in self.checks) / len(self.checks)
                if self.checks else 1.0)


def _tools(traj: dict) -> list[str]:
    return [s.get("tool", "") for s in traj.get("steps", [])]


def score_trajectory(traj: dict, spec: dict) -> TrajectoryResult:
    """spec keys (all optional):
      required_tools: [tool, ...]            must each appear >=1 time
      forbidden_tools: [tool, ...]           must never appear
      argument_constraints: [{tool, arg, equals?|contains?}]
      order_constraints: [[before, after], ...]  first(before) < first(after)
      answer_contains: [str, ...]            case-insensitive substrings
      answer_not_contains: [str, ...]
      max_steps: int
      max_repeated_tool_calls: int           loop guard, per tool
    """
    res = TrajectoryResult(traj_id=traj.get("id", "<unnamed>"))
    steps = traj.get("steps", [])
    tools = _tools(traj)
    answer = traj.get("final_answer", "")

    for tool in spec.get("required_tools", []):
        res.checks.append(CheckResult(
            f"required_tool:{tool}", tool in tools,
            "" if tool in tools else "never called"))
    for tool in spec.get("forbidden_tools", []):
        res.checks.append(CheckResult(
            f"forbidden_tool:{tool}", tool not in tools,
            "called but forbidden" if tool in tools else ""))
    for c in spec.get("argument_constraints", []):
        calls = [s for s in steps if s.get("tool") == c["tool"]]
        ok, detail = False, f"no call to {c['tool']}"
        for s in calls:
            val = s.get("arguments", {}).get(c["arg"])
            if "equals" in c and val == c["equals"]:
                ok = True
            if "contains" in c and isinstance(val, str) \
                    and c["contains"].lower() in val.lower():
                ok = True
            if ok:
                detail = ""
                break
            detail = f"{c['tool']}.{c['arg']}={val!r} violates constraint"
        res.checks.append(CheckResult(
            f"argument:{c['tool']}.{c['arg']}", ok, detail))
    for before, after in spec.get("order_constraints", []):
        if before not in tools or after not in tools:
            ok, detail = False, "missing tool for order check"
        else:
            ok = tools.index(before) < tools.index(after)
            detail = "" if ok else f"{after} called before {before}"
        res.checks.append(CheckResult(f"order:{before}<{after}", ok, detail))
    for needle in spec.get("answer_contains", []):
        ok = needle.lower() in answer.lower()
        res.checks.append(CheckResult(
            f"answer_contains:{needle}", ok,
            "" if ok else "missing from final answer"))
    for needle in spec.get("answer_not_contains", []):
        ok = needle.lower() not in answer.lower()
        res.checks.append(CheckResult(
            f"answer_not_contains:{needle}", ok,
            "present in final answer" if not ok else ""))
    if "max_steps" in spec:
        ok = len(steps) <= spec["max_steps"]
        res.checks.append(CheckResult(
            "max_steps", ok, f"{len(steps)} steps > {spec['max_steps']}"
            if not ok else ""))
    if "max_repeated_tool_calls" in spec:
        limit = spec["max_repeated_tool_calls"]
        worst = max((tools.count(t) for t in set(tools)), default=0)
        res.checks.append(CheckResult(
            "loop_guard", worst <= limit,
            f"a tool was called {worst} times > {limit}" if worst > limit else ""))
    return res


@dataclass
class GateReport:
    results: list[TrajectoryResult]
    threshold: float

    @property
    def pass_rate(self) -> float:
        return (sum(r.passed for r in self.results) / len(self.results)
                if self.results else 0.0)

    @property
    def gate_passed(self) -> bool:
        return bool(self.results) and self.pass_rate >= self.threshold

    def check_breakdown(self) -> dict[str, tuple[int, int]]:
        """check name -> (passed, total) across trajectories."""
        out: dict[str, list[int]] = {}
        for r in self.results:
            for c in r.checks:
                slot = out.setdefault(c.name, [0, 0])
                slot[0] += c.passed
                slot[1] += 1
        return {k: (v[0], v[1]) for k, v in sorted(out.items())}

    def render(self) -> str:
        lines = []
        for r in self.results:
            lines.append(f"[{'PASS' if r.passed else 'FAIL'}] {r.traj_id} "
                         f"score={r.score:.2f}")
            for c in r.checks:
                if not c.passed:
                    lines.append(f"    x {c.name}: {c.detail}")
        lines.append("per-check breakdown:")
        for name, (p, t) in self.check_breakdown().items():
            lines.append(f"    {name}: {p}/{t}")
        lines.append(
            f"pass rate {sum(r.passed for r in self.results)}/"
            f"{len(self.results)} = {self.pass_rate:.3f} "
            f"(threshold {self.threshold:.3f}) -> "
            f"GATE {'PASSED' if self.gate_passed else 'FAILED'}")
        return "\n".join(lines)


def run_gate(trajectories: list[dict], spec: dict,
             threshold: float = 0.8) -> GateReport:
    return GateReport([score_trajectory(t, spec) for t in trajectories],
                      threshold)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Trajectory CI gate")
    ap.add_argument("--trajectories", required=True,
                    help="JSON file: list of trajectories")
    ap.add_argument("--spec", required=True, help="JSON spec file")
    ap.add_argument("--threshold", type=float, default=0.8)
    args = ap.parse_args(argv)
    trajectories = json.loads(Path(args.trajectories).read_text())
    spec = json.loads(Path(args.spec).read_text())
    report = run_gate(trajectories, spec, args.threshold)
    print(report.render())
    return 0 if report.gate_passed else 1


if __name__ == "__main__":
    sys.exit(main())
