import sys

import pytest
from agent import __main__ as cli
from agent import api, dispatcher, harness, service
from backend.main import app as backend
from backend.tests.signin import as_both
from fastapi.testclient import TestClient

SETTINGS = {
    "config_version": 1,
    "model": "qwen/qwen3.8-27b",
    "reasoning_effort": "default",
}

client = TestClient(service.app)
db = TestClient(backend, headers=as_both())


@pytest.fixture
def calls(monkeypatch) -> list[tuple]:
    made: list[tuple] = []
    monkeypatch.setattr(harness, "run_claim", lambda *args: made.append(("run", *args)))
    monkeypatch.setattr(harness, "resume_claim", lambda c: made.append(("resume", c)))
    monkeypatch.setattr(
        dispatcher, "dispatch", lambda *args: made.append(("dispatch", *args))
    )
    return made


def latest() -> dict:
    return db.get("/api/dispatches/latest").json()


def test_running_a_claim(calls):
    response = client.post("/claims/CLM-1001/run")
    assert response.status_code == 202
    assert calls[0][:2] == ("run", "CLM-1001")
    assert calls[0][2]


def test_resuming_a_claim(calls, monkeypatch):
    monkeypatch.setattr(harness, "take_paused", lambda claim_id: (claim_id, "worker"))
    monkeypatch.setattr(harness, "resume", lambda *args: calls.append(args))
    assert client.post("/claims/CLM-1001/resume").status_code == 202
    assert calls == [("CLM-1001", "worker")]


def test_a_claim_that_isnt_paused_isnt_resumed(calls):
    response = client.post("/claims/CLM-1001/resume")
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "CLM-1001 has no handler's answer to resume with"
    )
    assert calls == []


def test_a_dispatch_is_created_through_the_backend_and_worked(calls):
    response = client.post("/dispatches", json={"concurrency": 3})
    assert response.status_code == 202
    run = latest()
    assert calls == [("dispatch", run["run_id"], 3)]
    assert run["kind"] == "dispatch"
    assert run["concurrency"] == 3
    assert run["model"] == "qwen/qwen3.8-27b"
    assert run["reasoning_effort"] == "default"
    assert run["config_version"] == 1
    assert run["status"] == "finished"
    assert not service.run_lock.locked()


def test_an_evaluation_is_created_with_its_set_and_worked(calls):
    body = {"concurrency": 5, "eval_set": "held_out", "tiny": True}
    assert client.post("/evaluations", json=body).status_code == 202
    (_, run_id, concurrency) = calls[0]
    run = db.get(f"/api/runs/{run_id}").json()
    assert concurrency == 5
    assert (run["kind"], run["eval_set"], run["tiny"]) == (
        "evaluation",
        "held_out",
        True,
    )
    assert len(run["claims"]) == 5
    # The stand-in for the dispatcher works none of the copies
    assert run["status"] == "stopped"


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/dispatches", {"concurrency": 3}),
        ("/evaluations", {"concurrency": 3, "eval_set": "evaluation", "tiny": False}),
    ],
)
def test_a_second_start_is_refused_while_a_run_is_going(calls, path, body):
    service.take_run_lock("something")
    try:
        response = client.post(path, json=body)
    finally:
        service.release_run_lock()
    assert response.status_code == 409
    assert response.json()["detail"] == "Not now: something is running"
    assert calls == []


@pytest.mark.parametrize("concurrency", [0, 26])
def test_n_is_from_1_to_25(calls, concurrency):
    response = client.post("/dispatches", json={"concurrency": concurrency})
    assert response.status_code == 422


def test_a_dispatch_that_breaks_is_marked_failed(monkeypatch):
    def broken(run_id: str, concurrency: int) -> None:
        raise RuntimeError("The backend went away")

    monkeypatch.setattr(dispatcher, "dispatch", broken)
    client.post("/dispatches", json={"concurrency": 2})
    run = latest()
    assert run["status"] == "failed"
    assert run["error"] == "RuntimeError: The backend went away"
    assert not service.run_lock.locked()


def test_starting_marks_runs_cut_off_by_a_restart_as_stopped():
    run = api.create_dispatch(3, SETTINGS)
    with TestClient(service.app):
        pass
    assert db.get(f"/api/runs/{run['run_id']}").json()["status"] == "stopped"


def test_every_operation_has_an_id_and_a_summary():
    paths = service.app.openapi()["paths"].values()
    ops = [op for methods in paths for op in methods.values()]
    assert {op["operationId"] for op in ops} == {
        "run_claim",
        "resume_claim",
        "start_dispatch",
        "start_evaluation",
        "start_round",
        "answer_proposal",
    }
    assert all(op["summary"] for op in ops)


def test_the_command_line_works_one_claim(calls, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent", "CLM-1001"])
    monkeypatch.setattr(cli, "load_dotenv", lambda **_: None)
    cli.main()
    assert calls[0][:2] == ("run", "CLM-1001")


def test_the_command_line_no_longer_works_the_queue(calls, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent", "--cap", "5"])
    monkeypatch.setattr(cli, "load_dotenv", lambda **_: None)
    with pytest.raises(SystemExit):
        cli.main()
    assert calls == []


def test_ctrl_c_ends_the_command_line_at_once(calls, monkeypatch, capsys):
    """LangGraph waits for a node to finish before Ctrl-C reaches the code, so the
    command line ends the process itself; every step is saved."""
    handlers = {}
    flushed = []
    monkeypatch.setattr(sys, "argv", ["agent", "CLM-1001"])
    monkeypatch.setattr(cli, "load_dotenv", lambda **_: None)
    monkeypatch.setattr(cli.signal, "signal", lambda s, h: handlers.update({s: h}))
    monkeypatch.setattr(cli.tracing, "flush", lambda: flushed.append(True))
    cli.main()
    assert handlers == {cli.signal.SIGINT: cli.stop, cli.signal.SIGTERM: cli.stop}

    def exit_now(code: int):
        raise SystemExit(code)

    monkeypatch.setattr(cli.os, "_exit", exit_now)
    flushed.clear()
    with pytest.raises(SystemExit) as stopped:
        cli.stop(cli.signal.SIGINT, None)
    assert stopped.value.code == 130
    assert flushed == [True]
    assert "carries on" in capsys.readouterr().out


def test_a_round_is_started_for_the_handler_who_asked(monkeypatch):
    started = []
    monkeypatch.setattr(service.improver, "start_round", started.append)
    response = client.post("/rounds", json={"handler_id": "HND-01"})
    assert response.status_code == 202
    assert started == ["HND-01"]
    assert not service.run_lock.locked()


def test_starting_also_stops_rounds_a_restart_cut_off(monkeypatch):
    stopped = []
    monkeypatch.setattr(
        service.improver_api, "stop_open_rounds", lambda: stopped.append(1)
    )
    with TestClient(service.app):
        pass
    assert stopped == [1]


def test_the_service_refuses_to_start_without_the_key(monkeypatch):
    monkeypatch.delenv("UNDERCOVER_API_KEY")
    with (
        pytest.raises(RuntimeError, match="UNDERCOVER_API_KEY is missing"),
        TestClient(service.app),
    ):
        pass
