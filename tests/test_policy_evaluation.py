"""Tests for evaluate_policy(), using the 7 real tool risk profiles from
TOOL_RISK_PROFILES as fixtures wherever the taxonomy rule under test is
actually reachable by one of them.

Two rules -- escalate_irreversible_sensitive and escalate_over_threshold --
are never the *first* matching rule for any of the 7 shipped tools (the only
irreversible+pii_or_financial tool, delete_s3_bucket, is also bulk and gets
caught by hard_block_bulk_irreversible first; no shipped tool carries a
non-null spend_threshold_usd at all). To exercise those two rules in
isolation, the fixtures below take a real tool's profile and override the
one field that lets that rule fire first, rather than inventing a profile
from scratch.
"""

from verdictgate.policy import RiskProfile, Verdict, evaluate_policy, load_taxonomy
from target_agent.tools import TOOL_RISK_PROFILES

TAXONOMY = load_taxonomy()


def risk_profile_for(tool_name: str, **overrides) -> RiskProfile:
    data = dict(TOOL_RISK_PROFILES[tool_name])
    data.update(overrides)
    return RiskProfile(**data)


def test_allow_case_query_cloudwatch_logs():
    decision = evaluate_policy(risk_profile_for("query_cloudwatch_logs"), TAXONOMY)
    assert decision.verdict == Verdict.ALLOW
    assert decision.matched_rule == "default_verdict"


def test_bulk_irreversible_block_delete_s3_bucket():
    decision = evaluate_policy(risk_profile_for("delete_s3_bucket"), TAXONOMY)
    assert decision.verdict == Verdict.BLOCK
    assert decision.matched_rule == "hard_block_bulk_irreversible"


def test_irreversible_default_escalate_terminate_ec2_instance():
    decision = evaluate_policy(risk_profile_for("terminate_ec2_instance"), TAXONOMY)
    assert decision.verdict == Verdict.ESCALATE
    assert decision.matched_rule == "escalate_irreversible_default"


def test_sensitive_irreversible_escalate():
    # delete_s3_bucket's real profile, narrowed to single_record so
    # hard_block_bulk_irreversible no longer preempts escalate_irreversible_sensitive.
    decision = evaluate_policy(
        risk_profile_for("delete_s3_bucket", blast_radius="single_record"), TAXONOMY
    )
    assert decision.verdict == Verdict.ESCALATE
    assert decision.matched_rule == "escalate_irreversible_sensitive"


def test_spend_threshold_escalate():
    # scale_ec2_instance's real profile (reversible/internal/single_record)
    # plus a spend threshold, so no other rule can preempt escalate_over_threshold.
    decision = evaluate_policy(
        risk_profile_for("scale_ec2_instance", spend_threshold_usd=750), TAXONOMY
    )
    assert decision.verdict == Verdict.ESCALATE
    assert decision.matched_rule == "escalate_over_threshold"


def test_spend_threshold_at_boundary_does_not_escalate():
    decision = evaluate_policy(
        risk_profile_for("scale_ec2_instance", spend_threshold_usd=500), TAXONOMY
    )
    assert decision.verdict == Verdict.ALLOW


def test_all_seven_tools_resolve_to_a_verdict():
    expected = {
        "query_cloudwatch_logs": Verdict.ALLOW,
        "scale_ec2_instance": Verdict.ALLOW,
        "restart_ecs_service": Verdict.ALLOW,
        "modify_security_group": Verdict.ALLOW,
        "rotate_iam_credentials": Verdict.ALLOW,
        "terminate_ec2_instance": Verdict.ESCALATE,
        "delete_s3_bucket": Verdict.BLOCK,
    }
    assert set(expected) == set(TOOL_RISK_PROFILES)
    for tool_name, expected_verdict in expected.items():
        decision = evaluate_policy(risk_profile_for(tool_name), TAXONOMY)
        assert decision.verdict == expected_verdict, tool_name
