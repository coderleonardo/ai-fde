"""Running an agent app's work on a thread of its own once it has answered, so the app
says it took the work at once and works on, however long the work takes."""

from collections.abc import Callable
from threading import Thread

Work = Callable[[], object]


def in_background(name: str, work: Work) -> None:
    Thread(target=work, name=name).start()
