"""Live profile filtering: skip profiles that don't meet quality criteria."""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Optional

import structlog
from playwright.async_api import Page

from releasi.linkedin import selectors

logger = structlog.get_logger()


@dataclass
class ProfileFilters:
    """Per-campaign filter configuration."""
    no_photo: bool = False
    min_connections: Optional[int] = None
    exclude_open_to_work: bool = False
    # Skip profiles whose newest visible post/comment is older than this many
    # days, or that show no dated activity at all. None = off.
    max_inactive_days: Optional[int] = None

    @property
    def any_enabled(self) -> bool:
        return (self.no_photo or self.min_connections is not None
                or self.exclude_open_to_work or self.max_inactive_days is not None)


def inactivity_skip(signals: Optional[dict], max_days: int) -> Optional[str]:
    """Pure decision for the activity filter. Returns a short detail string
    ("Nd" or "none") when the profile should be skipped, else None.

    Fails open when the Activity card wasn't read at all (no signals, or no
    Activity section on the page): that's a rendering gap, not inactivity.
    """
    if not signals or not signals.get("activity_section"):
        return None
    newest = signals.get("activity_newest_days")
    if newest is not None:
        return f"{int(newest)}d" if newest > max_days else None
    # Activity card present but no dated post/comment in it ("hasn't posted
    # yet", or only undated items): treated as inactive.
    return "none"


def _activity_settled(signals: Optional[dict]) -> bool:
    """True once the Activity card has rendered something we can judge."""
    if not signals or not signals.get("activity_section"):
        return False
    return bool(signals.get("activity_newest_days") is not None or signals.get("activity_empty_text"))


class ProfileFilter:
    """Check a loaded LinkedIn profile page against filter criteria."""

    async def check(self, page: Page, filters: ProfileFilters) -> Optional[str]:
        """
        Returns a skip reason string if the profile should be filtered out,
        or None if the profile passes all filters.
        """
        if filters.no_photo and not await self._has_photo(page):
            logger.info("profile_filter.no_photo")
            return "filter_no_photo"

        if filters.min_connections is not None:
            count = await self._get_connection_count(page)
            if count is None:
                # Fail open: selector couldn't read the count (LinkedIn DOM change
                # or restricted profile visibility). Don't block the lead — per
                # CLAUDE.md "Safety checks should fail open".
                logger.info("profile_filter.connections_unknown_fail_open", min=filters.min_connections)
                return None
            if count < filters.min_connections:
                logger.info("profile_filter.low_connections", count=count, min=filters.min_connections)
                return f"filter_low_connections:{count}"

        if filters.exclude_open_to_work and await self._is_open_to_work(page):
            logger.info("profile_filter.open_to_work")
            return "filter_open_to_work"

        if filters.max_inactive_days is not None:
            signals = await self._read_activity(page)
            detail = inactivity_skip(signals, filters.max_inactive_days)
            logger.info(
                "profile_filter.activity",
                newest_days=(signals or {}).get("activity_newest_days"),
                section=(signals or {}).get("activity_section"),
                items=(signals or {}).get("activity_items_seen"),
                max_days=filters.max_inactive_days,
                skip=detail,
            )
            if detail:
                return "filter_inactive"

        return None

    async def _read_activity(self, page: Page, attempts: int = 4, gap_s: float = 1.0) -> Optional[dict]:
        """Read the Activity card from the already-loaded profile (one DOM read,
        no navigation or scrolling). Re-reads a few times while the card is
        still rendering so a slow load isn't mistaken for inactivity."""
        from releasi.linkedin import profile_signals
        signals = None
        for i in range(attempts):
            try:
                raw = await asyncio.wait_for(page.evaluate(profile_signals._JS), timeout=3.0)
                signals = profile_signals.summarize(raw or {})
            except Exception as e:
                logger.debug("profile_filter.activity_read_failed", error=str(e)[:200])
            if _activity_settled(signals):
                break
            if i < attempts - 1:
                await asyncio.sleep(gap_s)
        return signals

    async def _has_photo(self, page: Page) -> bool:
        """Check whether the profile has a real photo (not a placeholder)."""
        # Primary: JS-based CDN URL check — immune to CSS class name churn.
        # Real profile photos are served from media.licdn.com/dms/image.
        # Ghost/default avatars use static.licdn.com or have no meaningful src.
        try:
            result = await page.evaluate("""
                () => {
                    // Candidates: profile picture images in the top card area.
                    const imgs = document.querySelectorAll(
                        'img[class*="profile-picture"], img[class*="pv-top-card"], ' +
                        '.pv-top-card__non-self-photo-wrapper img, ' +
                        'main img[alt*="photo" i], main img[alt*="profile" i]'
                    );
                    for (const img of imgs) {
                        const src = img.src || img.getAttribute('src') || '';
                        if (!src) continue;
                        if (src.includes('media.licdn.com/dms/image')) return true;
                        if (src.includes('static.licdn.com') ||
                            src.includes('/ghost/') ||
                            src.includes('default-avatar')) return false;
                    }
                    return null;
                }
            """)
            if result is True:
                return True
            if result is False:
                return False
            # null = no candidates found — fall through to CSS selectors
        except Exception:
            pass

        # Fallback: CSS class-based selectors (may break when LinkedIn ships new classes)
        for sel in selectors.PROFILE_NO_PHOTO:
            try:
                if await page.locator(sel).count() > 0:
                    return False
            except Exception:
                continue

        for sel in selectors.PROFILE_PHOTO:
            try:
                if await page.locator(sel).count() > 0:
                    return True
            except Exception:
                continue

        # If neither found, assume photo exists (fail open)
        return True

    async def _get_connection_count(self, page: Page) -> Optional[int]:
        """
        Extract the connection count from the profile page.
        Parses text like "500+", "127", "1,234" into an integer.
        Returns None if the count can't be determined.

        LinkedIn now uses obfuscated CSS class names that change with each
        deploy, so CSS selectors are unreliable. Primary strategy is JS
        content-matching: find the element labelled "connections" and read
        the number from its parent's text. CSS selectors are tried as a
        fallback for any older LinkedIn layouts still in the wild.
        """
        # Primary: JS content-based search (robust against obfuscated classes).
        #
        # CRITICAL: the count must come from the actual "<N>+ connections" label,
        # NOT the mutual-connections line ("Matt, Frank and 45 other mutual
        # connections"). LinkedIn renders the real count as a single element
        # whose text is exactly "500+ connections" — the number and the word
        # are no longer in separate child nodes, so matching an exact
        # "connections" label and reading the parent no longer works.
        #
        # We scan every element and match the anchored pattern
        # ^<digits>+? connections$ against its OWN text. The anchor guarantees
        # the text starts with the number, so the mutual line (which starts
        # with names) can never match. We additionally skip anything containing
        # "mutual" as a belt-and-suspenders guard.
        try:
            result = await page.evaluate(r"""
                () => {
                    const els = document.querySelectorAll('a, span, p, li');
                    for (const el of els) {
                        const t = (el.innerText || el.textContent || '').trim();
                        if (/mutual/i.test(t)) continue;
                        const m = t.match(/^([\d,]+)\+?\s*connections?$/i);
                        if (m) return m[1].replace(/,/g, '');
                    }
                    return null;
                }
            """)
            if result is not None:
                count = self._parse_count(str(result))
                if count is not None:
                    return count
        except Exception:
            pass

        # Fallback: CSS selectors (may work on older/cached LinkedIn layouts).
        # Guard against the mutual-connections line: the substring-matching
        # `span:has-text("connections")` selector also matches "... mutual
        # connections", so we require the text to anchor on the count and
        # reject anything mentioning "mutual" before parsing.
        for sel in selectors.PROFILE_CONNECTION_COUNT:
            try:
                for locator in await page.locator(sel).all():
                    text = (await locator.text_content() or "").strip()
                    if not text or "mutual" in text.lower():
                        continue
                    if re.match(r"^[\d,]+\+?\s*connections?$", text, re.I):
                        return self._parse_count(text)
            except Exception:
                continue
        return None

    async def _is_open_to_work(self, page: Page) -> bool:
        """
        Detect the LinkedIn "Open to Work" badge on a profile page.

        Primary: JS content scan — find any element whose trimmed text is exactly
        "Open to work" (case-insensitive). Robust against obfuscated class names.
        Fallback: img alt attribute and aria-label attribute selectors.
        Fails open (returns False) if detection is uncertain.
        """
        try:
            found = await page.evaluate("""
                () => {
                    // Badge text in the profile intro section
                    const els = document.querySelectorAll('div, span, p');
                    for (const el of els) {
                        const t = (el.innerText || el.textContent || '').trim().toLowerCase();
                        if (t === 'open to work') return true;
                    }
                    return false;
                }
            """)
            if found:
                return True
        except Exception:
            pass

        # Fallback: profile photo alt text includes "open to work"
        for sel in selectors.OPEN_TO_WORK:
            try:
                if await page.locator(sel).count() > 0:
                    return True
            except Exception:
                continue

        return False

    @staticmethod
    def _parse_count(text: str) -> Optional[int]:
        """Parse connection count text: '500+' -> 500, '1,234' -> 1234."""
        cleaned = text.replace(",", "").replace("+", "").strip()
        match = re.search(r"\d+", cleaned)
        if match:
            return int(match.group())
        return None
