"""Detect LinkedIn safety signals: limits, CAPTCHAs, session expiry."""
from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Optional

import structlog
from playwright.async_api import Page

from releasi.linkedin.selectors import (
    WEEKLY_LIMIT_BANNERS, RATE_LIMIT_MODAL,
    CAPTCHA_INDICATORS, LOGIN_URL_PATTERNS,
)

logger = structlog.get_logger()

# True when the element is rendered on screen: real size, intersects the
# viewport, and neither it nor an ancestor is hidden or fully transparent.
_ON_SCREEN_JS = """(el) => {
  const r = el.getBoundingClientRect();
  if (r.width < 2 || r.height < 2) return false;
  const vw = window.innerWidth || document.documentElement.clientWidth;
  const vh = window.innerHeight || document.documentElement.clientHeight;
  if (r.right <= 0 || r.bottom <= 0 || r.left >= vw || r.top >= vh) return false;
  for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
    const cs = window.getComputedStyle(n);
    if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse') return false;
    if (parseFloat(cs.opacity) === 0) return false;
  }
  return true;
}"""


class DetectionType(str, enum.Enum):
    NONE = "none"
    WEEKLY_LIMIT = "weekly_limit"
    RATE_LIMIT_MODAL = "rate_limit_modal"
    CAPTCHA = "captcha"
    SESSION_EXPIRED = "session_expired"


@dataclass
class DetectionResult:
    detected: DetectionType = DetectionType.NONE
    details: Optional[str] = None

    @property
    def is_clear(self) -> bool:
        return self.detected == DetectionType.NONE

    @property
    def requires_cooldown(self) -> bool:
        return self.detected in (
            DetectionType.WEEKLY_LIMIT,
            DetectionType.RATE_LIMIT_MODAL,
        )

    @property
    def requires_manual_intervention(self) -> bool:
        return self.detected in (
            DetectionType.CAPTCHA,
            DetectionType.SESSION_EXPIRED,
        )


class LimitDetector:
    """Detects LinkedIn safety signals on the current page."""

    async def _try_selectors(self, page: Page, selectors: list, timeout_ms: int = 2000) -> bool:
        """Try a list of selectors, return True if any match."""
        for selector in selectors:
            try:
                locator = page.locator(selector)
                count = await locator.count()
                if count > 0:
                    return True
            except Exception:
                continue
        return False

    async def _visible_captcha_selector(self, page: Page) -> Optional[str]:
        """Return the first CAPTCHA selector with an element actually on screen.

        LinkedIn's messaging page keeps a background challenge iframe in the
        DOM (hidden or parked off-screen) on every load, so a bare element count
        flagged a CAPTCHA after every follow-up message. A real challenge is
        rendered: non-zero size, inside the viewport, not hidden or transparent.
        Fails open (returns None) if the page can't be evaluated.
        """
        for selector in CAPTCHA_INDICATORS:
            try:
                locator = page.locator(selector)
                count = await locator.count()
                if count == 0:
                    continue
                for i in range(count):
                    on_screen = await locator.nth(i).evaluate(_ON_SCREEN_JS)
                    if on_screen:
                        return selector
                logger.debug("detector.captcha_hidden_match", selector=selector, count=count)
            except Exception:
                continue
        return None

    async def check_after_action(self, page: Page) -> DetectionResult:
        """Run all detection checks. Call after every LinkedIn action."""
        # Check session first (cheapest check)
        if not self._is_session_valid(page):
            logger.warning("detector.session_expired")
            return DetectionResult(
                detected=DetectionType.SESSION_EXPIRED,
                details="Redirected to login page",
            )

        # Check for CAPTCHA
        captcha_selector = await self._visible_captcha_selector(page)
        if captcha_selector:
            logger.warning("detector.captcha_detected", selector=captcha_selector, url=page.url)
            return DetectionResult(
                detected=DetectionType.CAPTCHA,
                details="CAPTCHA challenge detected",
            )

        # Check for weekly limit banner
        if await self._try_selectors(page, WEEKLY_LIMIT_BANNERS):
            logger.warning("detector.weekly_limit_reached")
            return DetectionResult(
                detected=DetectionType.WEEKLY_LIMIT,
                details="Weekly invitation limit banner detected",
            )

        # Check for rate limit modal
        if await self._try_selectors(page, RATE_LIMIT_MODAL):
            logger.warning("detector.rate_limit_modal")
            return DetectionResult(
                detected=DetectionType.RATE_LIMIT_MODAL,
                details="Rate limit modal detected",
            )

        return DetectionResult()

    async def is_weekly_limit_reached(self, page: Page) -> bool:
        return await self._try_selectors(page, WEEKLY_LIMIT_BANNERS)

    async def is_captcha_present(self, page: Page) -> bool:
        return await self._visible_captcha_selector(page) is not None

    def _is_session_valid(self, page: Page) -> bool:
        url = page.url
        for pattern in LOGIN_URL_PATTERNS:
            if pattern in url:
                return False
        return True
