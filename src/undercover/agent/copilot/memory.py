"""The Copilot's memory of each handler, in AgentCore Memory, apart from the claim
agent's memory of customers.

The handler is whoever the sign-in says, never a name from the model or the message;
one handler's memories are never used for another. A turn's message and answer go
in, and nothing else: no tool calls, no tool results and never the sign-in.
"""

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.store.base import BaseStore

from agent import memory

SETTING = "UNDERCOVER_COPILOT_MEMORY_ID"
RECALL_LIMIT = 5
UNREACHABLE = memory.UNREACHABLE


def store() -> BaseStore | None:
    """The Copilot's memory, when its setting is there."""
    return memory.store(SETTING)


def recall(memories: BaseStore, handler_id: str, message: str) -> list[str]:
    """What the Copilot remembers about one handler that bears on their message:
    their preferences and the facts they told it."""
    found = memories.search(("handlers", handler_id), query=message, limit=RECALL_LIMIT)
    return [item.value["content"] for item in found]


def save(
    memories: BaseStore, handler_id: str, conversation_id: str, said: str, answer: str
) -> None:
    """Save a turn's message and answer, with the handler as the actor and the
    conversation as the session."""
    namespace = (handler_id, conversation_id)
    memories.put(namespace, "message", {"message": HumanMessage(said)})
    memories.put(namespace, "answer", {"message": AIMessage(answer)})
