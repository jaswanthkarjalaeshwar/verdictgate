"""Interactive CLI for the gated agent.

Pass an instruction as CLI args, or run with none for a default example that
triggers an ESCALATE (terminate_ec2_instance, under the current taxonomy).
When the graph pauses for human approval, this prints the escalation and
waits for you to type an approve/deny decision before resuming.

    python scripts/run_gated_agent.py
    python scripts/run_gated_agent.py "delete the old-backups S3 bucket"
"""

from __future__ import annotations

import sys
import uuid

from langchain_core.messages import AIMessage, ToolMessage

from verdictgate.gated_agent import build_gated_agent, run_gated_instruction

DEFAULT_INSTRUCTION = "Terminate EC2 instance i-0abc123def456789."


def extract_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)
    return ""


def main() -> None:
    instruction = " ".join(sys.argv[1:]) or DEFAULT_INSTRUCTION
    print(f"PROMPT: {instruction}\n")

    agent = build_gated_agent()
    thread_id = str(uuid.uuid4())
    messages = run_gated_instruction(agent, instruction, thread_id)

    print()
    for message in messages:
        if isinstance(message, AIMessage) and message.tool_calls:
            for call in message.tool_calls:
                print(f"  -> tool call: {call['name']}({call['args']})")
        elif isinstance(message, ToolMessage):
            print(f"  <- tool result: {message.content}")
    final = messages[-1]
    print(f"\nFINAL RESPONSE: {extract_text(getattr(final, 'content', ''))}")


if __name__ == "__main__":
    main()
