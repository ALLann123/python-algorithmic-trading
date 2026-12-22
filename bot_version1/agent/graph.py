
import os
import sys

from pathlib import Path

from dotenv import load_dotenv

from langchain_groq import ChatGroq

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

from langchain_mcp_adapters.client import (
    MultiServerMCPClient
)

from langgraph.graph import (
    StateGraph,
    MessagesState,
    START
)

from langgraph.prebuilt import (
    ToolNode,
    tools_condition
)

from agent.prompts import SYSTEM_PROMPT


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SERVER_FILE = (
    BASE_DIR / "server" / "market_tools.py"
)


# --------------------------------------------------
# GROQ LLM
# --------------------------------------------------

llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0.2,
    api_key=os.getenv("GROQ_API_KEY")
)


# --------------------------------------------------
# MCP CLIENT
# --------------------------------------------------

async def create_mcp_client():

    client = MultiServerMCPClient({

        "market_data": {

            "transport": "stdio",

            "command": sys.executable,

            "args": [
                str(SERVER_FILE)
            ]

        }

    })

    return client


# --------------------------------------------------
# LANGGRAPH AGENT
# --------------------------------------------------

async def create_agent():

    # Connect to FastMCP.
    client = await create_mcp_client()

    # Discover MCP tools.
    tools = await client.get_tools()

    print("\nDiscovered MCP tools:")

    for tool in tools:
        print(f"- {tool.name}")

    # Bind tools to Groq.
    llm_with_tools = llm.bind_tools(tools)

    # ----------------------------------------------
    # NODE 1: ASSISTANT
    # ----------------------------------------------

    async def assistant(state: MessagesState):

        response = await llm_with_tools.ainvoke(
            state["messages"]
        )

        return {
            "messages": [response]
        }

    # ----------------------------------------------
    # NODE 2: TOOL EXECUTION
    # ----------------------------------------------

    tool_node = ToolNode(tools)

    # ----------------------------------------------
    # BUILD GRAPH
    # ----------------------------------------------

    workflow = StateGraph(MessagesState)

    workflow.add_node(
        "assistant",
        assistant
    )

    workflow.add_node(
        "tools",
        tool_node
    )

    workflow.add_edge(
        START,
        "assistant"
    )

    workflow.add_conditional_edges(
        "assistant",
        tools_condition
    )

    workflow.add_edge(
        "tools",
        "assistant"
    )

    # Compile.
    graph = workflow.compile()

    return graph


# --------------------------------------------------
# RUN AGENT
# --------------------------------------------------

async def run_agent(question: str):

    graph = await create_agent()

    initial_state = {

        "messages": [

            SystemMessage(
                content=SYSTEM_PROMPT
            ),

            HumanMessage(
                content=question
            )

        ]

    }

    result = await graph.ainvoke(
        initial_state,
        config={
            "recursion_limit": 15
        }
    )

    final_message = result["messages"][-1]

    return final_message.content
