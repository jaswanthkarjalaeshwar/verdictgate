# VerdictGate

VerdictGate is a reusable LangGraph middleware layer that intercepts an
agent's tool calls, scores them against a risk policy, and returns one of
three verdicts: `ALLOW`, `BLOCK`, or `ESCALATE`.

This repo currently covers Phase 1 (scaffolding + risk taxonomy) and Phase 2
(a disposable cloud-ops "target agent" for VerdictGate to protect). The
interception layer and policy evaluation logic land in later phases.

## Layout

- `verdictgate/` — the VerdictGate package: risk taxonomy (`taxonomy.yaml`)
  and pydantic policy schema (`policy.py`).
- `target_agent/` — a mocked cloud-ops agent with 7 AWS-style tools
  (`tools.py`) and a minimal LangGraph ReAct loop (`agent.py`). No tool here
  touches real infrastructure; every action is logged and returns a fake
  success payload.
- `scripts/run_target_agent.py` — ungated baseline smoke test. Runs a few
  example prompts through the target agent with no policy check, for
  before/after contrast once VerdictGate is wired in.
- `tests/` — taxonomy/policy schema tests.

## Setup

```bash
pip install -e .
export ANTHROPIC_API_KEY=your-key-here
```

## Usage

```bash
python scripts/run_target_agent.py
```

## Testing

```bash
pytest tests/
```
