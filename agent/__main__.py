"""`uv run -m agent CLM-1001`: work one claim in this process."""

import argparse
import os
import signal
from types import FrameType
from uuid import uuid4

from dotenv import load_dotenv

from agent import harness, tracing

STOPPED = 130  # the exit code for Ctrl-C


def stop(signum: int, frame: FrameType | None) -> None:
    """End the process at once on Ctrl-C or a restart, as a crash would.

    LangGraph waits for a node to finish before Ctrl-C reaches the code. Every step
    is saved, so the next run carries on from the last one.
    """
    print("Stopped. The next run carries on from the last saved step.", flush=True)
    tracing.flush()
    os._exit(STOPPED)


def main() -> None:
    """Carry on with what was left, then work the named claim."""
    load_dotenv(override=True)
    parser = argparse.ArgumentParser(
        prog="uv run -m agent", description="Run the UnderCover Agent."
    )
    parser.add_argument("claim", help="a waiting claim to work, such as CLM-1001")
    args = parser.parse_args()
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        print(harness.run_claim(args.claim, str(uuid4())))
    finally:
        tracing.flush()


if __name__ == "__main__":
    main()
