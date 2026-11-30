"""CAPTCHA detection must only fire for a challenge that is actually on screen.

LinkedIn's messaging page keeps a background challenge iframe in the DOM, which
made the old count-based check log a CAPTCHA after every follow-up message.
Runs against local HTML in headless Chromium (no network); skips if no browser.
"""
from __future__ import annotations

import pytest

from releasi.linkedin.detector import DetectionType, LimitDetector

playwright_api = pytest.importorskip("playwright.async_api")

FRAME = '<iframe title="recaptcha challenge expires in two minutes" src="about:blank" {attrs}></iframe>'

CASES = [
    ("no captcha element", "<p>hello</p>", False),
    ("visible challenge iframe", FRAME.format(attrs='style="width:300px;height:400px"'), True),
    ("visible #captcha-challenge", '<div id="captcha-challenge" style="width:200px;height:200px">x</div>', True),
    ("visibility hidden", FRAME.format(attrs='style="visibility:hidden;width:300px;height:400px"'), False),
    ("parent display none", '<div style="display:none">' + FRAME.format(attrs='style="width:300px;height:400px"') + "</div>", False),
    ("parked off-screen", FRAME.format(attrs='style="position:absolute;top:-10000px;width:300px;height:400px"'), False),
    ("zero size", FRAME.format(attrs='style="width:0;height:0;border:0"'), False),
    ("transparent parent", '<div style="opacity:0">' + FRAME.format(attrs='style="width:300px;height:400px"') + "</div>", False),
    ("hidden one plus visible one", FRAME.format(attrs='style="visibility:hidden"') + FRAME.format(attrs='style="width:300px;height:400px"'), True),
]


@pytest.fixture(scope="module")
async def page():
    async with playwright_api.async_playwright() as p:
        try:
            browser = await p.chromium.launch()
        except Exception as exc:  # pragma: no cover - no local browser
            pytest.skip(f"chromium unavailable: {exc}")
        pg = await browser.new_page(viewport={"width": 1280, "height": 800})
        try:
            yield pg
        finally:
            await browser.close()


@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("name,html,expected", CASES, ids=[c[0] for c in CASES])
async def test_captcha_requires_on_screen_element(page, name, html, expected):
    await page.set_content(f"<html><body>{html}</body></html>")
    det = LimitDetector()
    assert await det.is_captcha_present(page) is expected
    result = await det.check_after_action(page)
    assert (result.detected == DetectionType.CAPTCHA) is expected
