"""The daily quiet-day alert fires only when an account should have sent and did not."""
import asyncio
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from releasi.scheduler import runner
from releasi.scheduler.runner import quiet_day_reason


def r(**kw):
    base = dict(sent=0, open_campaigns=1, campaigns_with_pending=1, weekly_cap_hit=False, paused=False)
    base.update(kw)
    return quiet_day_reason(**base)


def test_unexplained_silence_alerts():
    assert r() is None


def test_expected_silences():
    assert r(sent=3) == "sent"
    assert r(open_campaigns=0) == "no_open_campaign"
    assert r(weekly_cap_hit=True) == "weekly_cap"
    assert r(campaigns_with_pending=0) == "no_pending_leads"
    assert r(paused=True) == "account_paused"


class FakeRepo:
    def __init__(self, accounts, campaigns, sent_by_since, pending):
        self.accounts, self.campaigns, self.sent_by_since, self.pending = accounts, campaigns, sent_by_since, pending

    async def list_active_accounts(self):
        return self.accounts

    async def get_invite_campaigns(self, account_id):
        return self.campaigns

    async def get_pending_leads_via_assignments(self, campaign_id, limit=None):
        return ["lead"] if self.pending.get(campaign_id) else []

    async def count_connection_requests_since(self, account_id, since):
        # cumulative count of sends at/after `since`
        return sum(n for t, n in self.sent_by_since if t >= since)


def _run(monkeypatch, local_now, repo):
    posted = []

    async def fake_repo():
        return repo, SimpleNamespace(close=lambda: asyncio.sleep(0))

    async def fake_notify(text):
        posted.append(text)

    monkeypatch.setattr(runner, "_get_repo", fake_repo)
    monkeypatch.setattr(runner, "slack_notify", fake_notify)
    monkeypatch.setattr(runner, "_acct_local_now", lambda a: local_now)
    monkeypatch.setattr(runner, "get_settings", lambda: SimpleNamespace(work_days=[0, 1, 2, 3, 4]))
    asyncio.run(runner.check_no_activity_alert())
    return posted


ACC = SimpleNamespace(id="a", name="Nicolas", dispatch_mode=None, weekly_limit=170, paused_until=None)
TZ = ZoneInfo("America/Toronto")
WEEKDAY_CAMP = SimpleNamespace(id="c1", name="FR CGP", weekend_enabled=False)


def test_monday_after_weekend_is_silent(monkeypatch):
    monday = datetime(2026, 12, 14, 5, 0, tzinfo=TZ)  # looks at Sunday
    repo = FakeRepo([ACC], [WEEKDAY_CAMP], [], {"c1": True})
    assert _run(monkeypatch, monday, repo) == []


def test_missed_weekday_alerts(monkeypatch):
    tuesday = datetime(2026, 12, 15, 5, 0, tzinfo=TZ)  # looks at Monday
    repo = FakeRepo([ACC], [WEEKDAY_CAMP], [], {"c1": True})
    posted = _run(monkeypatch, tuesday, repo)
    assert len(posted) == 1 and "FR CGP" in posted[0] and "Mon 14 Dec" in posted[0]


def test_weekly_cap_reached_is_silent(monkeypatch):
    saturday = datetime(2026, 12, 12, 5, 0, tzinfo=TZ)  # looks at Friday
    monday_utc = datetime(2026, 12, 7, 6, 0)  # within the week, before Friday
    weekend_camp = SimpleNamespace(id="c1", name="FR CGP", weekend_enabled=True)
    repo = FakeRepo([ACC], [weekend_camp], [(monday_utc, 170)], {"c1": True})
    assert _run(monkeypatch, saturday, repo) == []
