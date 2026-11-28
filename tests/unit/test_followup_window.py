"""Follow-up pacing helpers: local-day cap boundary and per-cycle spreading."""
from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

from releasi.scheduler import runner


def test_allowance_spreads_cap_over_window():
    now = datetime(2026, 11, 28, 14, 0)
    end = now + timedelta(hours=8)  # 16 cycles left
    assert runner._followup_cycle_allowance(15, now, end) == 1
    assert runner._followup_cycle_allowance(15, now, now + timedelta(hours=2)) == 4  # 4 cycles
    assert runner._followup_cycle_allowance(3, now, now + timedelta(minutes=10)) == 3  # last cycle
    assert runner._followup_cycle_allowance(0, now, end) == 0
    assert runner._followup_cycle_allowance(-2, now, end) == 0


def test_day_start_is_local_midnight_in_utc():
    acct = SimpleNamespace(timezone="America/Toronto")
    fixed = datetime(2026, 11, 28, 19, 30, tzinfo=runner._dt_tz.utc).astimezone(
        __import__("zoneinfo").ZoneInfo("America/Toronto"))
    with mock.patch.object(runner, "_acct_local_now", return_value=fixed):
        assert runner._acct_day_start_utc(acct) == datetime(2026, 11, 28, 5, 0)
    # 00:20 UTC on the 28th is still the 27th in Toronto
    late = datetime(2026, 11, 28, 0, 20, tzinfo=runner._dt_tz.utc).astimezone(
        __import__("zoneinfo").ZoneInfo("America/Toronto"))
    with mock.patch.object(runner, "_acct_local_now", return_value=late):
        assert runner._acct_day_start_utc(acct) == datetime(2026, 11, 27, 5, 0)
