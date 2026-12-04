"""The Copilot's memory of each handler, in LangGraph's Postgres store in Lakebase, in
the Copilot app's own schema, apart from the claim agent's memory of customers.

The handler is whoever the sign-in says, never a name from the model or the message;
one handler's memories are never used for another. A turn's message and answer go
in, and nothing else: no tool calls, no tool results and never the sign-in. With no
embeddings index, recalling finds the handler's newest memories.
"""

from langgraph.store.base import BaseStore

from agent import memory

RECALL_LIMIT = 5
UNREACHABLE = memory.UNREACHABLE


def store() -> BaseStore | None:
    """The Copilot's memory, in Lakebase when LAKEBASE_ENDPOINT is set."""
    return memory.store()


def recall(memories: BaseStore, handler_id: str, message: str) -> list[str]:
    """What the Copilot remembers about one handler, newest first."""
    del message  # no embeddings index: the newest memories, not the closest
    found = memories.search(("handlers", handler_id), limit=RECALL_LIMIT)
    return [item.value["content"] for item in found]


def save(
    memories: BaseStore, handler_id: str, conversation_id: str, said: str, answer: str
) -> None:
    """Save a turn's message and answer under the handler, keyed by the
    conversation, so a conversation keeps its latest exchange."""
    memories.put(
        ("handlers", handler_id),
        conversation_id,
        {"content": f"The handler said: {said}\nThe Copilot answered: {answer}"},
    )
