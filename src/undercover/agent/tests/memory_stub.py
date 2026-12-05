"""A stand-in for AgentCore Memory, which tests never reach."""

from collections.abc import Iterable
from datetime import UTC, datetime

from langgraph.store.base import BaseStore, Op, PutOp, Result, SearchItem, SearchOp


class StandInMemory(BaseStore):
    """Keeps each event put, and answers each search with the memories given, as
    AgentCore's records under the searched namespace. Set `unreachable` to an error
    to raise it, as boto3 does when AgentCore can't be reached."""

    def __init__(self, memories: dict[str, list[str]] | None = None) -> None:
        self.events: list[tuple[tuple[str, ...], str]] = []
        self.searches: list[tuple[tuple[str, ...], str]] = []
        self.memories = memories or {}  # a record's namespace, and its texts
        self.unreachable: Exception | None = None

    def batch(self, ops: Iterable[Op]) -> list[Result]:
        if self.unreachable:
            raise self.unreachable
        return [self.answer(op) for op in ops]

    async def abatch(self, ops: Iterable[Op]) -> list[Result]:
        return self.batch(ops)

    def answer(self, op: Op) -> Result:
        if isinstance(op, PutOp):
            self.events.append((op.namespace, (op.value or {})["message"].text))
            return None
        if isinstance(op, SearchOp):
            self.searches.append((op.namespace_prefix, op.query or ""))
            prefix = "/" + "/".join(op.namespace_prefix) + "/"
            now = datetime.now(UTC)
            return [
                SearchItem(
                    namespace=op.namespace_prefix,
                    key=f"{namespace}{i}",
                    value={"content": text, "namespaces": [namespace]},
                    created_at=now,
                    updated_at=now,
                )
                for namespace, texts in self.memories.items()
                if namespace.startswith(prefix)
                for i, text in enumerate(texts)
            ]
        raise NotImplementedError(type(op))
