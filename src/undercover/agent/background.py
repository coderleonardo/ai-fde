"""Running an AgentCore app's work on a thread of its own, registered with the app
as an async task until it ends, however it ends, so the app's ping says
HealthyBusy, and a Runtime session lasts, while any work is going."""

from collections.abc import Callable
from threading import Thread

from bedrock_agentcore import BedrockAgentCoreApp

Work = Callable[[], object]


def in_background(app: BedrockAgentCoreApp, name: str, work: Work) -> None:
    task = app.add_async_task(name)

    def run() -> None:
        try:
            work()
        finally:
            app.complete_async_task(task)

    Thread(target=run, name=name).start()
