"""Telling the app, every minute, that a piece of work is still going."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Event, Thread

EVERY = 60.0  # seconds; the app counts work it hasn't heard of for five minutes stopped


@contextmanager
def heartbeat(send: Callable[[], object]) -> Iterator[None]:
    """Call send every minute while the work inside runs, and stop when it ends."""
    done = Event()

    def beat() -> None:
        while not done.wait(EVERY):
            send()

    beating = Thread(target=beat, daemon=True)
    beating.start()
    try:
        yield
    finally:
        done.set()
        beating.join()
