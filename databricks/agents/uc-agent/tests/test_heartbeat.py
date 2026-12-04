import time

from agent import heartbeat


def test_it_beats_while_the_work_runs_and_stops_after(monkeypatch):
    monkeypatch.setattr(heartbeat, "EVERY", 0.01)
    beats: list[int] = []
    with heartbeat.heartbeat(lambda: beats.append(1)):
        time.sleep(0.1)
    after = len(beats)
    assert after >= 2
    time.sleep(0.05)
    assert len(beats) == after


def test_it_stops_when_the_work_fails(monkeypatch):
    monkeypatch.setattr(heartbeat, "EVERY", 0.01)
    beats: list[int] = []
    try:
        with heartbeat.heartbeat(lambda: beats.append(1)):
            raise RuntimeError("The work failed")
    except RuntimeError:
        pass
    after = len(beats)
    time.sleep(0.05)
    assert len(beats) == after
