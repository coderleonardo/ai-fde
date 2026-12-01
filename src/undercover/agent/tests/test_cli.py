import sys

import pytest
from agent import __main__ as cli
from agent import harness


@pytest.fixture
def calls(monkeypatch) -> list[tuple]:
    made: list[tuple] = []
    monkeypatch.setattr(harness, "run_claim", lambda *args: made.append(("run", *args)))
    return made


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
