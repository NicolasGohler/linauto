""""Pause invites only": campaign stays active for follow-ups, sends no invites."""
import asyncio
import inspect
from types import SimpleNamespace

from releasi.db.repository import Repository
from releasi.scheduler import runner


def test_invite_campaigns_excludes_connections_paused():
    a = SimpleNamespace(id="a", connections_paused=False)
    b = SimpleNamespace(id="b", connections_paused=True)
    legacy = SimpleNamespace(id="c")  # row loaded before the column existed

    class _Repo:
        async def get_active_campaigns(self, account_id):
            return [a, b, legacy]

    got = asyncio.run(Repository.get_invite_campaigns(_Repo(), "acct"))
    assert [c.id for c in got] == ["a", "c"]


def test_only_followups_use_all_active_campaigns():
    # Every connection-request path goes through get_invite_campaigns; the
    # follow-up dispatcher is the one place that still sees paused-invite campaigns.
    src = inspect.getsource(runner)
    assert src.count("get_active_campaigns(") == 1
    assert "get_active_campaigns(" in inspect.getsource(runner.dispatch_followups)
    for fn in (runner.dispatch, runner._dispatch_continuous, runner._dispatch_planned,
               runner.daily_planning_sweep, runner.pacing_watchdog):
        assert "get_active_campaigns(" not in inspect.getsource(fn)
