"""Campaign activity filter: skip leads with no recent visible activity."""
from __future__ import annotations

import pytest

from releasi.linkedin.profile_filter import (
    ProfileFilter, ProfileFilters, _activity_settled, inactivity_skip,
)


def sig(section=True, newest=None, empty=False, items=0):
    return {"activity_section": section, "activity_newest_days": newest,
            "activity_empty_text": empty, "activity_items_seen": items}


@pytest.mark.parametrize("signals,expected", [
    (None, None),                                   # nothing read: fail open
    (sig(section=False), None),                     # no Activity card: fail open
    (sig(newest=4, items=10), None),                # active
    (sig(newest=90, items=3), None),                # boundary: exactly 90 days kept
    (sig(newest=120, items=3), "120d"),             # older than threshold
    (sig(newest=365, items=1), "365d"),
    (sig(empty=True), "none"),                      # "hasn't posted yet"
    (sig(items=0), "none"),                         # card with no dated items
])
def test_inactivity_skip(signals, expected):
    assert inactivity_skip(signals, 90) == expected


def test_settled():
    assert not _activity_settled(None)
    assert not _activity_settled(sig(section=False))
    assert not _activity_settled(sig(items=0))
    assert _activity_settled(sig(newest=3, items=2))
    assert _activity_settled(sig(empty=True))


def test_any_enabled_includes_activity():
    assert not ProfileFilters().any_enabled
    assert ProfileFilters(max_inactive_days=90).any_enabled


class FakePage:
    """page.evaluate returns successive raw reads (last one repeats)."""
    def __init__(self, reads):
        self.reads = list(reads)
        self.calls = 0

    async def evaluate(self, js, *a):
        self.calls += 1
        return self.reads[min(self.calls - 1, len(self.reads) - 1)]




def raw(ages=None, empty=False, section=True):
    # summarize() reads activity_section/activity_ages/activity_empty_text from raw
    return {"activity_section": section, "activity_ages": ages or [], "activity_empty_text": empty}


@pytest.mark.asyncio
async def test_check_waits_for_slow_card_then_passes(monkeypatch):
    page = FakePage([raw(section=False), raw(ages=[]), raw(ages=["5d"])])
    reason = await ProfileFilter()._read_activity(page, attempts=4, gap_s=0)
    assert reason["activity_newest_days"] == 5
    assert page.calls == 3


@pytest.mark.asyncio
async def test_check_skips_inactive():
    page = FakePage([raw(ages=["5mo", "1yr"])])
    assert await ProfileFilter().check(page, ProfileFilters(max_inactive_days=90)) == "filter_inactive"


@pytest.mark.asyncio
async def test_check_keeps_recent():
    page = FakePage([raw(ages=["2mo", "1yr"])])
    assert await ProfileFilter().check(page, ProfileFilters(max_inactive_days=90)) is None


@pytest.mark.asyncio
async def test_check_skips_no_activity_after_retries():
    page = FakePage([raw(ages=[])])
    f = ProfileFilter()
    orig = f._read_activity
    async def fast(p):
        return await orig(p, attempts=3, gap_s=0)
    f._read_activity = fast
    assert await f.check(page, ProfileFilters(max_inactive_days=90)) == "filter_inactive"
    assert page.calls == 3


@pytest.mark.asyncio
async def test_check_fails_open_without_activity_card():
    page = FakePage([raw(section=False)])
    f = ProfileFilter()
    orig = f._read_activity
    async def fast(p):
        return await orig(p, attempts=2, gap_s=0)
    f._read_activity = fast
    assert await f.check(page, ProfileFilters(max_inactive_days=90)) is None


@pytest.mark.asyncio
async def test_check_fails_open_when_read_raises():
    class Boom:
        async def evaluate(self, *a):
            raise RuntimeError("detached")
    f = ProfileFilter()
    orig = f._read_activity
    async def fast(p):
        return await orig(p, attempts=2, gap_s=0)
    f._read_activity = fast
    assert await f.check(Boom(), ProfileFilters(max_inactive_days=90)) is None


def test_followup_priority_sort_is_stable():
    class C:
        def __init__(self, name, prio): self.name, self.followup_priority = name, prio
    cs = [C("gtm", 0), C("pe", 1), C("other", 0)]
    out = sorted(cs, key=lambda c: -(getattr(c, "followup_priority", 0) or 0))
    assert [c.name for c in out] == ["pe", "gtm", "other"]
