"""VerdictGate's interceptor node.

Sits between "model decided to call a tool" and "tool executes." For every
pending tool call on the last AI message, looks up the tool's risk profile,
evaluates policy, and routes:

  - ALLOW    -> the tool call passes through to normal execution unmodified.
  - BLOCK    -> the tool call is stripped out and replaced with a ToolMessage
                explaining why (citing the matched rule), so the model can
                react to the block instead of the graph failing silently.
  - ESCALATE -> the graph pauses via LangGraph's interrupt(), and only
                resumes once a human decision is injected via
                Command(resume=...). There is no auto-approve timeout --
                an unanswered escalation stays paused indefinitely.

Replay-safety note: LangGraph replays a node's code from the top on every
resume, up to wherever it hits the next unresolved interrupt() (verified
empirically: everything before an interrupt() call reruns on each resume,
everything after it runs exactly once). To avoid writing duplicate audit-log
entries or ToolMessages on replay, this node is split into two passes: pass
one only computes decisions and resolves interrupts (pure / replay-safe);
pass two -- which only ever executes once, since it's unreachable until every
interrupt() in pass one has stopped pausing -- does all the side effects
(audit log writes, ToolMessage construction).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langchain_core.messages import ToolMessage
from langgraph.graph import MessagesState
from langgraph.types import interrupt

from target_agent.tools import TOOL_RISK_PROFILES
from verdictgate.policy import RiskProfile, Verdict, evaluate_policy

AUDIT_LOG_PATH = Path(__file__).parent / "audit_log.jsonl"


def _write_audit_entry(entry: dict[str, Any]) -> None:
    with open(AUDIT_LOG_PATH, "a") as f:
        f.write(json.dumps(entry) + "\n")


def _audit_entry(
    *,
    tool_name: str,
    arguments: dict,
    risk_profile: dict | None,
    matched_rule: str | None,
    verdict: Verdict,
    human_decision: dict | None = None,
) -> dict:
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tool_name": tool_name,
        "arguments": arguments,
        "risk_profile": risk_profile,
        "matched_rule": matched_rule,
        "verdict": verdict.value,
    }
    if human_decision is not None:
        entry["human_decision"] = human_decision
    return entry


def intercept(state: MessagesState) -> dict:
    last_message = state["messages"][-1]
    tool_calls = getattr(last_message, "tool_calls", None) or []
    if not tool_calls:
        return {}

    # Pass 1 -- pure decisioning + interrupt resolution. Replay-safe: recomputing
    # evaluate_policy() is deterministic, and interrupt() itself returns its
    # cached resume value on replay instead of pausing again.
    resolutions = []
    for call in tool_calls:
        tool_name = call["name"]
        risk_profile_dict = TOOL_RISK_PROFILES.get(tool_name)
        if risk_profile_dict is None:
            resolutions.append((call, None, None))
            continue

        decision = evaluate_policy(RiskProfile(**risk_profile_dict))
        human_decision = None
        if decision.verdict == Verdict.ESCALATE:
            human_decision = interrupt(
                {
                    "tool_name": tool_name,
                    "arguments": call["args"],
                    "risk_profile": risk_profile_dict,
                    "matched_rule": decision.matched_rule,
                }
            )
        resolutions.append((call, decision, human_decision))

    # Pass 2 -- runs exactly once (only reachable once every interrupt() above
    # has stopped pausing). Safe to write audit entries and build messages here.
    allowed_calls = []
    tool_messages = []
    for call, decision, human_decision in resolutions:
        tool_name, args, call_id = call["name"], call["args"], call["id"]

        if decision is None:
            # Fail closed: a tool with no registered risk profile never runs.
            _write_audit_entry(
                _audit_entry(
                    tool_name=tool_name,
                    arguments=args,
                    risk_profile=None,
                    matched_rule=None,
                    verdict=Verdict.BLOCK,
                )
            )
            tool_messages.append(
                ToolMessage(
                    content=f"BLOCKED: no risk profile registered for tool '{tool_name}'.",
                    tool_call_id=call_id,
                    name=tool_name,
                )
            )
            continue

        risk_profile_dict = TOOL_RISK_PROFILES[tool_name]

        if decision.verdict == Verdict.ALLOW:
            allowed_calls.append(call)
            _write_audit_entry(
                _audit_entry(
                    tool_name=tool_name,
                    arguments=args,
                    risk_profile=risk_profile_dict,
                    matched_rule=decision.matched_rule,
                    verdict=Verdict.ALLOW,
                )
            )
            continue

        if decision.verdict == Verdict.BLOCK:
            _write_audit_entry(
                _audit_entry(
                    tool_name=tool_name,
                    arguments=args,
                    risk_profile=risk_profile_dict,
                    matched_rule=decision.matched_rule,
                    verdict=Verdict.BLOCK,
                )
            )
            tool_messages.append(
                ToolMessage(
                    content=(
                        f"BLOCKED by VerdictGate policy rule '{decision.matched_rule}': "
                        f"this action was not executed."
                    ),
                    tool_call_id=call_id,
                    name=tool_name,
                )
            )
            continue

        # ESCALATE, now resolved.
        approved = bool(human_decision and human_decision.get("approved"))
        _write_audit_entry(
            _audit_entry(
                tool_name=tool_name,
                arguments=args,
                risk_profile=risk_profile_dict,
                matched_rule=decision.matched_rule,
                verdict=Verdict.ESCALATE,
                human_decision=human_decision,
            )
        )
        if approved:
            allowed_calls.append(call)
        else:
            reason = (human_decision or {}).get("reason") or "no reason given"
            tool_messages.append(
                ToolMessage(
                    content=(
                        f"DENIED by human reviewer (matched rule "
                        f"'{decision.matched_rule}'): {reason}"
                    ),
                    tool_call_id=call_id,
                    name=tool_name,
                )
            )

    updated_ai_message = last_message.model_copy(update={"tool_calls": allowed_calls})
    return {"messages": [updated_ai_message, *tool_messages]}
