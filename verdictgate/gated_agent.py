"""The gated agent: target_agent's model wrapped with VerdictGate's interceptor.

target_agent/agent.py is left untouched -- this module composes target_agent's
model and tools with the interceptor into a NEW graph, keeping "the thing
being protected" and "the thing doing the protecting" cleanly separated. That
separation is what makes the interceptor + policy engine reusable middleware
rather than something baked into this one agent.

Graph:

    agent (call_model)
      |
      | has tool_calls?
      |---- no ----> END
      |---- yes ---> intercept
                         |
                         | any tool_calls survive ALLOW/ESCALATE-approved?
                         |---- yes ---> execute_tools ---> agent (loop)
                         |---- no  ---> agent (loop, sees BLOCK/DENY ToolMessages)

A MemorySaver checkpointer is required for interrupt()/resume to work --
LangGraph needs somewhere to persist state while a node is paused on an
ESCALATE. It's in-memory only (see README known limitations): escalations
do not survive a process restart.
"""

from __future__ import annotations

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, BaseMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Command

from target_agent.agent import MODEL_NAME, SYSTEM_PROMPT
from target_agent.tools import ALL_TOOLS
from verdictgate.interceptor import intercept


def route_after_intercept(state: MessagesState) -> str:
    for message in reversed(state["messages"]):
        if isinstance(message, AIMessage):
            return "execute_tools" if message.tool_calls else "call_model"
    return "call_model"


def build_gated_agent():
    model = ChatAnthropic(model=MODEL_NAME)
    model_with_tools = model.bind_tools(ALL_TOOLS)

    def call_model(state: MessagesState) -> dict:
        response = model_with_tools.invoke(state["messages"])
        return {"messages": [response]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", call_model)
    graph.add_node("intercept", intercept)
    graph.add_node("execute_tools", ToolNode(ALL_TOOLS))
    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", tools_condition, {"tools": "intercept", END: END})
    graph.add_conditional_edges(
        "intercept",
        route_after_intercept,
        {"execute_tools": "execute_tools", "call_model": "agent"},
    )
    graph.add_edge("execute_tools", "agent")

    return graph.compile(checkpointer=MemorySaver())


def _extract_text(content) -> str:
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


def _print_escalation(payload: dict) -> None:
    print("!" * 80)
    print("ESCALATION -- human approval required")
    print(f"  Tool:          {payload.get('tool_name')}")
    print(f"  Arguments:     {payload.get('arguments')}")
    print(f"  Matched rule:  {payload.get('matched_rule')}")
    print(f"  Risk profile:  {payload.get('risk_profile')}")
    print("!" * 80)


def _prompt_human_decision() -> dict:
    answer = input("Approve this action? [y/N]: ").strip().lower()
    approved = answer in ("y", "yes")
    reason = ""
    if not approved:
        reason = input("Reason for denial (optional): ").strip()
    return {"approved": approved, "reason": reason}


def run_gated_instruction(agent, instruction: str, thread_id: str) -> list[BaseMessage]:
    """Run an instruction through the gated agent to completion.

    Calling this again with the same thread_id continues that thread's
    conversation (the checkpointer persists history per thread_id) -- the
    system prompt is only injected on a thread's first turn, not resent on
    every follow-up.

    Any ESCALATE pause is handled with a terminal approve/deny prompt, then
    resumed via Command(resume=...), until the graph finishes with no
    interrupt pending.
    """
    config = {"configurable": {"thread_id": thread_id}}
    is_first_turn = not agent.get_state(config).values.get("messages")

    input_messages = [("user", instruction)]
    if is_first_turn:
        input_messages.insert(0, ("system", SYSTEM_PROMPT))

    result = agent.invoke({"messages": input_messages}, config=config)
    while "__interrupt__" in result:
        payload = result["__interrupt__"][0].value
        _print_escalation(payload)
        decision = _prompt_human_decision()
        result = agent.invoke(Command(resume=decision), config=config)
    return result["messages"]
