import logging

from langchain_core.runnables import RunnableConfig

from agents.graph.state import AgentState
from agents.memory.recall import recall_episodes

log = logging.getLogger(__name__)


async def recall(state: AgentState, config: RunnableConfig) -> dict:
    configurable = config.get("configurable", {})
    clerk_user_id = configurable.get("clerk_user_id")
    conversation_id = configurable.get("conversation_id")
    messages = state.get("messages") or []

    if not clerk_user_id or not conversation_id or not messages:
        return {"memories": []}

    memories = await recall_episodes(
        clerk_user_id, conversation_id, messages[-1].content
    )
    log.info(
        "Recall: %d memories (user=%s, conversation=%s)",
        len(memories),
        clerk_user_id,
        conversation_id,
    )
    return {"memories": memories}
