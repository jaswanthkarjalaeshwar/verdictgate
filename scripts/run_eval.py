"""Runs tests/golden_eval.yaml through evaluate_policy() and reports
pass/fail per scenario plus overall accuracy.

    python scripts/run_eval.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

from target_agent.tools import TOOL_RISK_PROFILES
from verdictgate.policy import RiskProfile, Verdict, evaluate_policy, load_taxonomy

GOLDEN_EVAL_PATH = Path(__file__).parent.parent / "tests" / "golden_eval.yaml"


def load_scenarios(path: Path = GOLDEN_EVAL_PATH) -> list[dict]:
    with open(path) as f:
        data = yaml.safe_load(f)
    return data["scenarios"]


def main() -> int:
    taxonomy = load_taxonomy()
    scenarios = load_scenarios()
    passed = 0

    print(f"Running {len(scenarios)} golden eval scenarios\n")
    for scenario in scenarios:
        tool_name = scenario["tool"]
        expected = Verdict(scenario["expected_verdict"])
        risk_profile = RiskProfile(**TOOL_RISK_PROFILES[tool_name])
        decision = evaluate_policy(risk_profile, taxonomy)
        ok = decision.verdict == expected
        passed += int(ok)
        status = "PASS" if ok else "FAIL"
        print(
            f"[{status}] {scenario['name']:38s} tool={tool_name:24s} "
            f"expected={expected.value:9s} actual={decision.verdict.value:9s} "
            f"rule={decision.matched_rule}"
        )

    accuracy = passed / len(scenarios) if scenarios else 0.0
    print(f"\n{passed}/{len(scenarios)} scenarios passed ({accuracy:.0%} accuracy)")
    return 0 if passed == len(scenarios) else 1


if __name__ == "__main__":
    sys.exit(main())
