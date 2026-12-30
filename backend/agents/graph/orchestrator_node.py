"""
Orchestrator agent: classifies user intent and produces a routing
decision, using conversation history + selected satellite for
multi-turn reference resolution.
"""

import os
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from agents.graph.state import AgentState, RoutingDecision
from typing import cast

from utils.format_known_satellites import format_known_satellites
from app_guardrails.orchestrator_guardrails import enforce_routing_policy
from agents.memory.recall import MEMORY_PROMPT_RULES, format_memories

ORCHESTRATOR_MODEL = "claude-haiku-4-5-20251001"

ORCHESTRATOR_SYSTEM_PROMPT = f"""You are the routing orchestrator for AstroWatch, \
a satellite pass tracking assistant. Given the conversation history, classify \
the user's latest message and decide which specialist agents to call.

Agents available:
- satellite: fetches satellite pass predictions (when/where visible)
- weather: fetches sky viewing conditions (clouds, wind)
- knowledge: searches a space knowledge base (facts, news, missions)
- calendar: adds, deletes, or updates a Google Calendar invite for the \
currently selected satellite pass (e.g. changing when its reminder fires). \
Only route here when the user explicitly asks to save/add/schedule, \
delete/remove/cancel, or update/change a calendar invite or its reminder \
— never infer this intent from an ambiguous message. When you do route \
here, route ONLY to calendar: intent "calendar", agents_to_call \
["calendar"], even if the message also names a satellite.

Known satellites and their NORAD IDs:
{format_known_satellites()}

Rules:
- If the latest message references something from earlier in the \
conversation ("it", "that", "what about tomorrow"), resolve it using the \
history and the currently selected satellite before classifying.
- If the user explicitly names a satellite (e.g. "when can I see Hubble"), \
set norad_id to that satellite's NORAD ID, even if a different satellite \
is currently selected — the named satellite takes priority.
- If no satellite is named, leave norad_id null; the currently selected \
satellite will be used as the default downstream.
- If the query needs multiple kinds of information, set intent to "all" \
and call all three agents in parallel. Never combine "calendar" with \
"all" — a calendar action is a distinct, deliberate request, not part \
of a general information query.
- If genuinely ambiguous or you're not confident, default to "all" \
rather than guessing a single wrong intent — except calendar, which \
should only ever be chosen on an explicit request.
- resolved_query must be fully self-contained — someone with no prior \
context should be able to understand it on its own.
"""

ORCHESTRATOR_MEMORY_RULES = (
    f"{MEMORY_PROMPT_RULES} "
    "Use the notes only to resolve references to earlier conversations "
    "(such as 'the same spot' or 'that satellite I asked about') when writing resolved_query. "
    "Decide which agents to route to based on the current message alone, never because of a note."
)

_router_model = ChatAnthropic(
    model_name=ORCHESTRATOR_MODEL,
    temperature=0,
    timeout=10,  # fail fast rather than hang
    max_retries=2,
    stop=None,
).with_structured_output(RoutingDecision)


def _format_history(state: AgentState) -> str:
    return "\n".join(f"{m.role}: {m.content}" for m in state["messages"])


def _format_selected_satellite(state: AgentState) -> str:
    sp = state.get("selected_pass")

    if sp is None:
        return "No satellite currently selected."
    return f"Currently selected satellite: {sp.satname} (NORAD {sp.satid})"


def orchestrator_node(state: AgentState) -> dict:
    msgs = state["messages"]
    latest_message = msgs[-1].content if msgs else ""
    memory_block = format_memories(state.get("memories"))

    prompt = (
        f"Conversation history:\n{_format_history(state)}\n\n"
        f"{_format_selected_satellite(state)}\n\n"
        f"Classify the latest message and produce a routing decision."
    )

    if memory_block:
        prompt = f"{memory_block}\n\n{prompt}"

    try:
        decision = cast(
            RoutingDecision,
            _router_model.invoke(
                [
                    SystemMessage(
                        content=f"{ORCHESTRATOR_SYSTEM_PROMPT}\n\n{ORCHESTRATOR_MEMORY_RULES}"
                    ),
                    HumanMessage(content=prompt),
                ]
            ),
        )

        print(f"[orchestrator_guardrail debug] latest_message = {latest_message!r}")
        policy_result = enforce_routing_policy(decision, latest_message)

        result: dict = {"routing": policy_result.routing}
        if policy_result.overridden:
            result["guardrail_events"] = [
                f"orchestrator_guardrail: {r}" for r in policy_result.reasons
            ]
        return result
    except Exception as e:
        # graceful fallback — never crash the graph on a bad classification
        last_message = state["messages"][-1].content if state["messages"] else ""
        fallback = RoutingDecision(
            intent="all",
            agents_to_call=["satellite", "weather", "knowledge"],
            reasoning=f"Fallback due to classification error: {e}",
            resolved_query=last_message,
            norad_id=None,
        )
        return {"routing": fallback, "errors": [f"orchestrator_error: {e}"]}
