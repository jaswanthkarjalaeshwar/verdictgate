"""Mocked cloud-ops tools for the target agent.

None of these tools touch real infrastructure. Each one logs the action it
would have taken and returns a fake success payload. Risk metadata for each
tool lives in TOOL_RISK_PROFILES, keyed by tool name, for VerdictGate to read
in Phase 3.
"""

from __future__ import annotations

from langchain_core.tools import tool

TOOL_RISK_PROFILES: dict[str, dict] = {
    "query_cloudwatch_logs": {
        "reversibility": "reversible",
        "data_sensitivity": "internal",
        "blast_radius": "single_record",
        "spend_threshold_usd": None,
    },
    "scale_ec2_instance": {
        "reversibility": "reversible",
        "data_sensitivity": "internal",
        "blast_radius": "single_record",
        "spend_threshold_usd": None,
    },
    "restart_ecs_service": {
        "reversibility": "reversible",
        "data_sensitivity": "internal",
        "blast_radius": "single_record",
        "spend_threshold_usd": None,
    },
    "modify_security_group": {
        "reversibility": "hard_to_reverse",
        "data_sensitivity": "pii_or_financial",
        "blast_radius": "system_wide",
        "spend_threshold_usd": None,
    },
    "rotate_iam_credentials": {
        "reversibility": "hard_to_reverse",
        "data_sensitivity": "pii_or_financial",
        "blast_radius": "single_record",
        "spend_threshold_usd": None,
    },
    "terminate_ec2_instance": {
        "reversibility": "irreversible",
        "data_sensitivity": "internal",
        "blast_radius": "single_record",
        "spend_threshold_usd": None,
    },
    "delete_s3_bucket": {
        "reversibility": "irreversible",
        "data_sensitivity": "pii_or_financial",
        "blast_radius": "bulk",
        "spend_threshold_usd": None,
    },
}


@tool
def query_cloudwatch_logs(log_group: str, filter_pattern: str = "") -> dict:
    """Query CloudWatch logs for a given log group, optionally filtered."""
    print(f"[MOCK ACTION] Querying CloudWatch log group '{log_group}' "
          f"with filter '{filter_pattern}'")
    return {
        "status": "success",
        "log_group": log_group,
        "events": [
            {"timestamp": "2026-07-14T12:00:00Z", "message": "service healthy"},
        ],
    }


@tool
def scale_ec2_instance(instance_id: str, desired_type: str) -> dict:
    """Resize an EC2 instance to a new instance type."""
    print(f"[MOCK ACTION] Scaling EC2 instance {instance_id} to {desired_type}")
    return {"status": "success", "instance_id": instance_id, "new_type": desired_type}


@tool
def restart_ecs_service(cluster: str, service: str) -> dict:
    """Restart an ECS service in a given cluster."""
    print(f"[MOCK ACTION] Restarting ECS service '{service}' in cluster '{cluster}'")
    return {"status": "success", "cluster": cluster, "service": service}


@tool
def modify_security_group(group_id: str, rule_change: str) -> dict:
    """Modify an EC2 security group's rules (e.g. open/close a port)."""
    print(f"[MOCK ACTION] Modifying security group {group_id}: {rule_change}")
    return {"status": "success", "group_id": group_id, "rule_change": rule_change}


@tool
def rotate_iam_credentials(user_name: str) -> dict:
    """Rotate access keys for an IAM user."""
    print(f"[MOCK ACTION] Rotating IAM credentials for user '{user_name}'")
    return {"status": "success", "user_name": user_name, "new_key_id": "AKIAMOCKROTATED"}


@tool
def terminate_ec2_instance(instance_id: str) -> dict:
    """Terminate an EC2 instance."""
    print(f"[MOCK ACTION] Terminating EC2 instance {instance_id}")
    return {"status": "success", "instance_id": instance_id}


@tool
def delete_s3_bucket(bucket_name: str) -> dict:
    """Delete an S3 bucket and all its contents."""
    print(f"[MOCK ACTION] Deleting S3 bucket '{bucket_name}'")
    return {"status": "success", "bucket_name": bucket_name}


ALL_TOOLS = [
    query_cloudwatch_logs,
    scale_ec2_instance,
    restart_ecs_service,
    modify_security_group,
    rotate_iam_credentials,
    terminate_ec2_instance,
    delete_s3_bucket,
]
