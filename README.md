# Verdictgate

Agent frameworks let a model decide to terminate an EC2 instance and decide
to delete an S3 bucket with the same amount of hesitation: none, unless the
model happens to feel like asking. Running the exact same prompts twice
against the ungated target agent in this repo produced `terminate_ec2_instance`
executing instantly both times — no confirmation, no pause — while
`delete_s3_bucket` stopped and asked a human both times, for a risk-equivalent
action. Same risk tier, inconsistent behavior, reproduced twice. That's not a
policy, it's a coin flip that happens to land the same way twice. VerdictGate
is a LangGraph middleware layer that removes the coin flip: it intercepts an
agent's tool calls before they execute, scores them against an explicit,
version-controlled risk policy, and deterministically returns `ALLOW`,
`BLOCK`, or `ESCALATE` — pausing the running graph for a real human decision
on the escalated cases, with every verdict written to an audit log.

## Try it with your own prompt

The cloud-ops tools are one example agent, not a hardcoded requirement — this
is a general-purpose interceptor. To see the policy engine reason about a
new action, run:

    python scripts/run_gated_agent.py

Then type any instruction. Try varying the risk profile of what you ask for:

- A read-only action ("check the logs for X") → ALLOWs instantly, no pause.
- An irreversible action ("terminate instance X") → ESCALATEs and waits for
  your approval in the terminal.
- A bulk, sensitive, irreversible action ("delete the X bucket") → BLOCKs
  outright, no override.

Every verdict gets appended to `verdictgate/audit_log.jsonl` regardless of
which path it took — open that file after a session to see the full
decision trail, including the matched rule name for each call.

To point VerdictGate at a genuinely different agent (not just a different
prompt against the same 7 tools), the only file that needs to change is
`target_agent/tools.py` — swap in your own tool functions and their entries
in `TOOL_RISK_PROFILES`, and the interceptor, policy engine, and audit log
work unmodified.

## Architecture

```
                 ┌─────────────┐
   instruction → │ call_model  │ ← target agent's LLM, bound to its tools
                 └──────┬──────┘
                        │ tool_call(s)?
                        ▼
                 ┌─────────────┐        TOOL_RISK_PROFILES[tool_name]
                 │ intercept   │ ─────► + verdictgate/taxonomy.yaml
                 └──────┬──────┘        (evaluate_policy)
                        │
        ┌───────────────┼────────────────────┐
        ▼                ▼                    ▼
      ALLOW             BLOCK               ESCALATE
        │            (ToolMessage:            │
        │             blocked + why)     interrupt() pauses the
        │                 │              graph, waits for a human
        ▼                 │              decision via Command(resume=...)
 ┌───────────────┐        │                    │
 │ execute_tools │        │            ┌───────┴────────┐
 └───────┬───────┘        │            ▼                ▼
         │                │        approved          denied
         │                │      (ToolMessage:     (ToolMessage:
         │                │       real result)       denied + why)
         │                │            │                │
         └────────────────┴────────────┴────────────────┘
                                │
                                ▼
                    verdictgate/audit_log.jsonl
                (every verdict + eventual human decision,
                 one JSON object per line)
                                │
                                ▼
                         back to call_model
```

## Layout

- `verdictgate/` — the middleware itself, and the only place that would need
  to change to protect a *different* agent's tools:
  - `taxonomy.yaml` — the risk taxonomy: dimensions, ordered rules, default
    verdict. Rule conditions are a small boolean-expression grammar, not
    arbitrary code.
  - `policy.py` — `Verdict`/`RiskProfile`/`Taxonomy`/`PolicyDecision` pydantic
    models, `load_taxonomy()`, and `evaluate_policy()` — the real rule engine,
    evaluated via a hand-written AST walker (`evaluate_condition()`) rather
    than `eval()`, since taxonomy.yaml could plausibly come from an untrusted
    source in a real deployment.
  - `interceptor.py` — the `intercept()` LangGraph node: looks up each pending
    tool call's risk profile, calls `evaluate_policy()`, and routes to
    ALLOW/BLOCK/ESCALATE. Writes every verdict (and the eventual human
    decision on escalations) to `audit_log.jsonl`.
  - `gated_agent.py` — composes target_agent's model node with the
    interceptor into a new graph (target_agent's own graph is untouched),
    with a `MemorySaver` checkpointer so `interrupt()`/resume works.
- `target_agent/` — a mocked cloud-ops agent with 7 AWS-style tools
  (`tools.py`) and a minimal LangGraph ReAct loop (`agent.py`). No tool here
  touches real infrastructure; every action is logged and returns a fake
  success payload. `TOOL_RISK_PROFILES` in `tools.py` is the only thing
  VerdictGate reads from this package — swap it (and the tools it describes)
  to protect an entirely different agent without touching `verdictgate/`.
- `scripts/`
  - `run_target_agent.py` — ungated baseline smoke test, no policy check.
  - `run_gated_agent.py` — interactive CLI: run an instruction through the
    gated agent; if it escalates, prompts you to approve/deny in the
    terminal.
  - `run_eval.py` — runs `tests/golden_eval.yaml` through `evaluate_policy()`
    and reports pass/fail + accuracy.
  - `demo.py` — the before/after demo: same 4 prompts through both the
    ungated and gated agents, side by side.
- `tests/` — taxonomy/policy schema tests, policy evaluation tests, and the
  golden eval set.

## Setup

```bash
pip install -e .
export ANTHROPIC_API_KEY=your-key-here
```

## Quickstart

```bash
python scripts/demo.py
```

This is the demo: it runs 4 prompts through both agents side by side. Watch
for the EC2-terminate prompt — the gated run will pause and print an
`ESCALATION` block asking you to approve or deny in the terminal, while the
ungated run just executes it. The S3-delete prompt shows the gated agent
`BLOCK`ing deterministically every time. After it finishes, check
`verdictgate/audit_log.jsonl` for the full audit trail of every verdict from
the run.

To exercise the escalation flow on its own:

```bash
python scripts/run_gated_agent.py
```

To check the policy engine against the golden eval set:

```bash
python scripts/run_eval.py
```

## Testing

```bash
pytest tests/
```

## Known limitations

- **Risk profiles are tool-level, not argument-aware.** `evaluate_policy()`
  scores a tool call using the tool's static `TOOL_RISK_PROFILES` entry, not
  its arguments — it can't yet distinguish "restart a dev service" from
  "restart a prod service," or "terminate a scratch instance" from
  "terminate a critical one." `tests/golden_eval.yaml` includes a few
  scenarios that make this concrete.
- **`modify_security_group` and `rotate_iam_credentials` are `hard_to_reverse`
  but not currently escalated by any rule** — only `irreversible` actions hit
  the catch-all escalate rule. The taxonomy has no rule keyed on
  `hard_to_reverse` alone today.
- **No persistent checkpointer.** `gated_agent.py` uses LangGraph's
  in-memory `MemorySaver`; a paused escalation does not survive a process
  restart. A durable checkpointer (e.g. backed by SQLite/Postgres) is a
  later concern.
- **`escalate_irreversible_default` is a Phase 3 addition, not part of the
  original Phase 1 taxonomy.** Without it, `terminate_ec2_instance`
  (irreversible/internal/single_record) matched none of the original three
  rules and fell through to `ALLOW` by default — see the comment in
  `taxonomy.yaml` for the reasoning.
