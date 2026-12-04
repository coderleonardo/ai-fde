"""Waiting, in code, for a dispatch or an evaluation the Copilot started: checking a
read a handler may use every few seconds, never calling the model meanwhile."""

import time

from agent.copilot import app_api

POLL_EVERY = 5.0  # seconds between looks at the run
WAIT_LIMIT = 15 * 60  # seconds before the Copilot says the work is still going


def wait_for(sign_in: str, run_id: str) -> dict:
    """The run once it has ended, or as it stands after 15 minutes."""
    deadline = time.monotonic() + WAIT_LIMIT
    run = app_api.get_run(sign_in, run_id)
    while run["status"] == "running" and time.monotonic() < deadline:
        time.sleep(POLL_EVERY)
        run = app_api.get_run(sign_in, run_id)
    return run


def agents_or_settings(sign_in: str, agents: int | None) -> int:
    """The claim agents the handler asked for, or the number in the settings."""
    return agents or app_api.get_settings(sign_in)["round_concurrency"]
