"""Account-hours campaigns must respect the campaign's weekend switch."""
from datetime import datetime
from types import SimpleNamespace

from releasi.scheduler import runner


def _setup(monkeypatch):
    monkeypatch.setattr(runner, "_continuous_window", lambda account: ("start", "end"))
    monkeypatch.setattr(runner, "get_settings", lambda: SimpleNamespace(work_days=[0, 1, 2, 3, 4]))


ACCOUNT = SimpleNamespace(id="a", timezone="Europe/London")
SAT = datetime(2026, 12, 12, 10)  # naive UTC, Saturday in London
MON = datetime(2026, 12, 14, 10)


def camp(weekend):
    return SimpleNamespace(weekend_enabled=weekend, send_timezone=None, send_start_hour=None, send_end_hour=None, name="c", id="c")


def test_weekend_off_closes_on_saturday(monkeypatch):
    _setup(monkeypatch)
    assert runner._send_window(ACCOUNT, camp(False), SAT) is None


def test_weekend_on_stays_open_on_saturday(monkeypatch):
    _setup(monkeypatch)
    assert runner._send_window(ACCOUNT, camp(True), SAT) == ("start", "end")


def test_weekday_open_either_way(monkeypatch):
    _setup(monkeypatch)
    assert runner._send_window(ACCOUNT, camp(False), MON) == ("start", "end")


def test_no_campaign_uses_account_window(monkeypatch):
    _setup(monkeypatch)
    assert runner._send_window(ACCOUNT, None, SAT) == ("start", "end")


def test_late_friday_utc_is_still_friday_in_toronto(monkeypatch):
    _setup(monkeypatch)
    toronto = SimpleNamespace(id="a", timezone="America/Toronto")
    sat_0200_utc = datetime(2026, 12, 12, 2)  # Fri 21:00 in Toronto
    assert runner._send_window(toronto, camp(False), sat_0200_utc) == ("start", "end")
