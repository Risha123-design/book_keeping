from langgraph.graph import StateGraph

from mcp_client.client import call_tool

from typing import TypedDict, Optional

class AgentState(TypedDict, total=False):
    farmer_id: str
    audio_path: Optional[str]
    transcript: Optional[str]
    confidence: Optional[float]
    language: Optional[str]
    intent: dict
    record: dict
    records: list[dict]
    confirmation: dict


async def asr_node(state: AgentState):
    res = await call_tool(
        "asr_transcribe",
        {"audio_path": state["audio_path"]}
    )

    return {**state, "transcript": res["text"]}

async def intent_node(state: AgentState):
    intent = await call_tool(
        "extract_intent",
        {"text": state["transcript"]}
    )
    return {**state, "intent": intent}


async def build_record_node(state: AgentState):
    records = state["intent"].get("records")
    if not records:
        records = [{
            "category": state["intent"]["category"],
            "type": state["intent"]["type"],
            "amount": state["intent"]["amount"],
            "text": state["transcript"],
            "quantity": state["intent"].get("quantity"),
            "unit": state["intent"].get("unit"),
            "price_per_unit": state["intent"].get("price_per_unit"),
            "price_unit": state["intent"].get("price_unit"),
        }]

    for record in records:
        record.setdefault("text", state["transcript"])

    return {**state, "record": records[0], "records": records}


async def confirm_node(state: AgentState):
    confirmation = await call_tool(
        "generate_confirmation",
        {
            "farmer_id": state["farmer_id"],
            "records": state["records"],
            "text": state["transcript"],
        }
    )

    return {**state, "confirmation": confirmation}
async def router_node(state: AgentState):
    if "audio_path" in state and state["audio_path"]:
        return "asr"
    else:
        return "intent"

# def build_graph():
#     graph = StateGraph(AgentState)

#     graph.add_node("asr", asr_node)
#     graph.add_node("intent", intent_node)
#     graph.add_node("record", build_record_node)
#     graph.add_node("confirm", confirm_node)

#     graph.set_entry_point("asr")
#     graph.add_edge("asr", "intent")
#     graph.add_edge("intent", "record")
#     graph.add_edge("record", "confirm")

#     return graph.compile()

def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("asr", asr_node)
    graph.add_node("intent", intent_node)
    graph.add_node("record", build_record_node)
    graph.add_node("confirm", confirm_node)

    graph.add_conditional_edges(
        "router",
        router_node,
        {
            "asr": "asr",
            "intent": "intent"
        }
    )

    graph.add_node("router", lambda x: x)

    graph.set_entry_point("router")

    graph.add_edge("asr", "intent")
    graph.add_edge("intent", "record")
    graph.add_edge("record", "confirm")

    return graph.compile()
