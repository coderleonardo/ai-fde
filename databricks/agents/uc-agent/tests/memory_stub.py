"""A stand-in for the Postgres store in Lakebase, which tests never reach: LangGraph's
own store in memory, which notes each put and search."""

from collections.abc import Iterable

from langgraph.store.base import Op, PutOp, Result, SearchOp
from langgraph.store.memory import InMemoryStore
from psycopg import OperationalError

UNREACHABLE = OperationalError("Lakebase can't be reached")


class StandInMemory(InMemoryStore):
    """Holds the memories given, as {namespace: {key: content}}, notes each put and
    each search's namespace, and raises `unreachable` when it is set, as psycopg
    does when Lakebase can't be reached."""

    def __init__(self, memories: dict[tuple[str, ...], dict[str, str]]) -> None:
        super().__init__()
        self.unreachable: Exception | None = None
        for namespace, items in memories.items():
            for key, content in items.items():
                self.put(namespace, key, {"content": content})
        self.puts: list[tuple[tuple[str, ...], str, str]] = []
        self.searches: list[tuple[str, ...]] = []

    def batch(self, ops: Iterable[Op]) -> list[Result]:
        ops = list(ops)
        if self.unreachable:
            raise self.unreachable
        for op in ops:
            if isinstance(op, PutOp) and hasattr(self, "puts"):  # not while seeding
                self.puts.append((op.namespace, op.key, (op.value or {})["content"]))
            if isinstance(op, SearchOp):
                self.searches.append(op.namespace_prefix)
        return super().batch(ops)
