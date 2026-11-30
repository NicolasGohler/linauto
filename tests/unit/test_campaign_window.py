"""Per-campaign send windows (Europe/Paris 12-18 on an America/Toronto account)."""
from datetime import datetime
from types import SimpleNamespace

from releasi.scheduler import pacing

WORK_DAYS = [0, 1, 2, 3, 4]


def _w(now, weekend=False):
    return pacing.campaign_window("acct", "camp", "Europe/Paris", 12, 18, now, WORK_DAYS, weekend)


def test_paris_window_stays_inside_12_18_local():
    # Monday 2026-11-30, Paris is UTC+1: 12:00-18:00 Paris = 11:00-17:00 UTC
    start, end = _w(datetime(2026, 11, 30, 6, 0))
    assert datetime(2026, 11, 30, 11, 0) <= start <= datetime(2026, 11, 30, 11, 30)
    assert datetime(2026, 11, 30, 16, 30) <= end <= datetime(2026, 11, 30, 17, 0)
    assert (end - start).total_seconds() >= 5 * 3600


def test_weekend_closed_unless_enabled():
    sat = datetime(2026, 12, 5, 12, 0)
    assert _w(sat) is None
    assert _w(sat, weekend=True) is not None


def test_window_is_stable_within_a_day_and_summer_offset():
    a = _w(datetime(2026, 11, 30, 6, 0))
    b = _w(datetime(2026, 11, 30, 15, 0))
    assert a == b
    # July: Paris UTC+2 -> 12:00 Paris = 10:00 UTC
    start, _ = _w(datetime(2026, 7, 6, 5, 0))
    assert datetime(2026, 7, 6, 10, 0) <= start <= datetime(2026, 7, 6, 10, 30)


def test_runner_gates_and_span(monkeypatch):
    from releasi.scheduler import runner

    acct = SimpleNamespace(id="acct", timezone="America/Toronto", name="N")
    monkeypatch.setattr(runner, "_continuous_window",
                        lambda a: (datetime(2026, 11, 30, 13, 45), datetime(2026, 11, 30, 21, 20)))
    pe = SimpleNamespace(id="camp", name="PE", send_timezone="Europe/Paris", send_start_hour=12,
                         send_end_hour=18, weekend_enabled=False)
    na = SimpleNamespace(id="na", name="NA", send_timezone=None, send_start_hour=None,
                         send_end_hour=None, weekend_enabled=False)
    at = lambda h, m=0: datetime(2026, 11, 30, h, m)  # noqa: E731

    assert not runner._campaign_open(acct, pe, at(10, 0))   # 11:00 Paris
    assert runner._campaign_open(acct, pe, at(14, 0))       # 15:00 Paris
    assert not runner._campaign_open(acct, pe, at(17, 30))  # 18:30 Paris
    assert not runner._campaign_open(acct, na, at(10, 0))
    assert runner._campaign_open(acct, na, at(20, 0))

    span = runner._account_send_window(acct, [pe, na], at(6))
    assert span[0] <= at(11, 30) and span[1] == at(21, 20)
    only_pe = runner._account_send_window(acct, [pe], at(6))
    assert only_pe == _w(at(6))
    # weekend: PE closed, account span falls back to the other campaigns
    sat = datetime(2026, 12, 5, 12, 0)
    assert runner._account_send_window(acct, [pe], sat) is None
    # bad timezone fails closed
    bad = SimpleNamespace(**{**pe.__dict__, "send_timezone": "Mars/Base"})
    assert runner._send_window(acct, bad, at(14)) is None
    assert runner._account_send_window(acct, [], at(6)) == runner._continuous_window(acct)
