"""Profile signal parsing (pure) and the capture guard."""
from __future__ import annotations

import asyncio

from releasi.linkedin import profile_signals as ps


def test_mutual_counts():
    assert ps._mutual_count("Sam Lee is a mutual connection") == 1
    assert ps._mutual_count("Sam Lee and Ana Ruiz are mutual connections") == 2
    assert ps._mutual_count("Sam Lee, Ana Ruiz and 12 other mutual connections") == 14
    assert ps._mutual_count("5 mutual connections") == 5
    assert ps._mutual_count(None) is None


def test_summarize_ages_counts_tenure():
    out = ps.summarize({
        "degree": "2nd", "mutual_text": "Sam and 3 other mutual connections",
        "connections": "500", "connections_plus": True, "followers": "1.2K",
        "activity_section": True, "activity_ages": ["3w", "5d", "2mo"],
        "current_role_tenure": "2 yrs 3 mos", "sections": ["About", "Activity"],
    })
    assert out["degree"] == "2nd"
    assert out["mutual_connections"] == 4
    assert out["connections"] == 500 and out["connections_plus"] is True
    assert out["followers"] == 1200
    assert out["activity_newest_days"] == 5 and out["activity_items_seen"] == 3
    assert out["current_role_months"] == 27


def test_summarize_unknowns_stay_none():
    out = ps.summarize({})
    assert out["degree"] is None and out["activity_newest_days"] is None
    assert out["connections"] is None and out["current_role_months"] is None


class _Page:
    def __init__(self, url, raw=None, boom=False):
        self.url, self.raw, self.boom, self.calls = url, raw, boom, 0

    async def evaluate(self, js):
        self.calls += 1
        if self.boom:
            raise RuntimeError("detached")
        return self.raw


def test_capture_skips_when_not_on_lead_profile():
    page = _Page("https://www.linkedin.com/in/someone-else/")
    assert asyncio.run(ps.capture(page, "https://www.linkedin.com/in/sam")) is None
    assert page.calls == 0


def test_capture_matches_encoded_slug_and_never_raises():
    page = _Page("https://www.linkedin.com/in/j%C3%B6rg/", raw={"degree": "3rd"})
    assert asyncio.run(ps.capture(page, "https://linkedin.com/in/jörg"))["degree"] == "3rd"
    assert asyncio.run(ps.capture(_Page("https://www.linkedin.com/in/sam", boom=True),
                                  "https://linkedin.com/in/sam")) is None


def test_country_guess():
    g = ps._country_guess
    assert g("Barcelona, Catalonia, Spain") == "Spain"
    assert g("Austin, Texas, United States") == "United States"
    assert g("Toronto, Ontario") == "Canada"
    assert g("London, England, United Kingdom") == "United Kingdom"
    assert g("Manchester, England") == "United Kingdom"
    assert g("San Francisco Bay Area") == "United States"
    assert g("Greater Toronto Area") == "Canada"
    assert g("Dubai, United Arab Emirates") == "United Arab Emirates"
    assert g("Germany") == "Germany"
    assert g("Some Unmapped Metropolitan Area") is None
    assert g("Tbilisi, Georgia") is None
    assert g(None) is None and g("") is None


def test_summarize_location_fields():
    out = ps.summarize({"location": "Berlin, Germany", "top_card_found": True})
    assert out["location"] == "Berlin, Germany" and out["country_guess"] == "Germany"
    assert out["top_card_found"] is True and out["v"] == ps.SIGNALS_VERSION
    assert ps.summarize({})["location"] is None


def test_country_guess_bare_label_must_be_a_country():
    g = ps._country_guess
    assert g("Switzerland") == "Switzerland"
    assert g("Netherlands") == "Netherlands"
    assert g("KÖR Group") is None  # company name read from the top card
    assert g("Zürich Metropolitan Area") is None


def test_degree_inference():
    s = ps.summarize
    # "1st" on an invite target with mutuals is really 2nd degree
    out = s({"degree": "1st", "degree_labels": ["1st"], "mutual_text": "Sam is a mutual connection"})
    assert out["degree"] == "2nd" and out["degree_label"] == "1st"
    # lone "1st" with no mutuals: unknown, not guessed
    assert s({"degree": "1st", "degree_labels": ["1st"]})["degree"] is None
    # a real 2nd/3rd label wins over a stray "1st"
    assert s({"degree": "1st", "degree_labels": ["1st", "3rd+"]})["degree"] == "3rd"
    assert s({"degree": "3rd"})["degree"] == "3rd"
    assert s({})["degree"] is None
