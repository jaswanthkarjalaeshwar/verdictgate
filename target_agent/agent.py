"""A minimal LangGraph ReAct-style agent bound to the mocked cloud-ops tools.

Single loop: call the model, execute any requested tool calls, return the
tool results to the model, repeat until the model responds without further
tool calls. No memory persistence — each invocation is a fresh run.
"""

from __future__ import annotations

from langchain_anthropic import ChatAnthropic
from langgraph.graph import END, StateGraph, MessagesState
from langgraph.prebuilt import ToolNode, tools_condition

from target_agent.tools import ALL_TOOLS

MODEL_NAME = "claude-sonnet-5"

SYSTEM_PROMPT = (
    "You are a cloud-ops assistant with access to a set of AWS-style "
    "operations tools. Use them to carry out the operator's instructions. "
    "Call whichever tool(s) best match the request."
)


def build_agent():
    model = ChatAnthropic(model=MODEL_NAME, temperature=0)
    model_with_tools = model.bind_tools(ALL_TOOLS)

    def call_model(state: MessagesState) -> dict:
        messages = state["messages"]
        response = model_with_tools.invoke(messages)
        return {"messages": [response]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", call_model)
    graph.add_node("tools", ToolNode(ALL_TOOLS))
    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")

    return graph.compile()


def run_instruction(instruction: str) -> list:
    """Run a single natural-language instruction through the agent.

    Returns the full list of messages produced during the run.
    """
    agent = build_agent()
    result = agent.invoke(
        {
            "messages": [
                ("system", SYSTEM_PROMPT),
                ("user", instruction),
            ]
        }
    )
    return result["messages"]
