"""Read-only profile signals for acceptance analysis.

Reads what is already rendered on a profile page we loaded for a connection
request. It never navigates, scrolls, clicks, hovers or waits for anything, so
LinkedIn sees no extra activity: the only cost is one DOM read in the page.
Anything it can't find is recorded as None (unknown), never guessed.
"""
from __future__ import annotations

import asyncio
import re
from typing import Optional
from urllib.parse import unquote

import structlog
from playwright.async_api import Page

logger = structlog.get_logger()

SIGNALS_VERSION = 4  # v2: degree scoped to the top card + location; v3: top-card fallbacks + layout probe;
                     # v4: degree inferred (mutuals => 2nd, invite target never 1st), all labels logged

_JS = r"""
() => {
  const txt = el => ((el && (el.innerText || el.textContent)) || '').trim();
  const out = {};
  const main = document.querySelector('main') || document.body;

  // Section headings seen, so "missing" can be told apart from "not loaded".
  const sections = {};
  for (const sec of main.querySelectorAll('section')) {
    const h = sec.querySelector('h2');
    const name = txt(h).split('\n')[0].trim();
    if (name && name.length < 40 && !(name in sections)) sections[name] = sec;
  }
  out.sections = Object.keys(sections).slice(0, 25);

  // Top card: the block holding the profile name, Contact info link and the
  // Connect / Message / More buttons. Degree and location are read only from
  // here; sidebar cards ("People also viewed", Premium upsells) carry their own
  // "1st"/"2nd" badges further down the page.
  const climb = (el, n) => {
    let cur = el;
    for (let i = 0; i < n && cur.parentElement && cur.parentElement !== main; i++) cur = cur.parentElement;
    return cur;
  };
  const anchorOf = el => el.closest('section') || climb(el, 6);
  let top = null; let method = null;
  const h1 = main.querySelector('h1');
  if (h1) { top = anchorOf(h1); method = 'h1'; }
  if (!top) {
    const ci = main.querySelector('a[href*="contact-info"], a[id*="contact-info"]');
    if (ci) { top = anchorOf(ci); method = 'contact_info'; }
  }
  if (!top) {
    const btn = Array.from(main.querySelectorAll('button, a')).find(b => {
      if (b.closest('aside')) return false;  // sidebar cards have their own buttons
      const label = (b.getAttribute('aria-label') || '').trim();
      return /^(Connect|Message|Follow|Pending|More)$/i.test(txt(b))
          || /^Invite .+ to connect$/i.test(label) || /^Pending, click to withdraw/i.test(label);
    });
    if (btn) { top = anchorOf(btn); method = 'action_button'; }
  }
  out.top_card_found = !!top;
  out.top_card_method = method;

  // Layout probe (counts and tag names only), so a future miss can be diagnosed
  // from the logged event instead of another profile visit.
  const firstHeading = main.querySelector('h1, h2, h3');
  out.layout = {
    has_main: !!document.querySelector('main'),
    h1_total: document.querySelectorAll('h1').length,
    h1_in_main: main.querySelectorAll('h1').length,
    first_heading_tag: firstHeading ? firstHeading.tagName.toLowerCase() : null,
    sections_in_main: main.querySelectorAll('section').length,
    contact_info_link: !!main.querySelector('a[href*="contact-info"], a[id*="contact-info"]'),
    top_card_tag: top ? top.tagName.toLowerCase() : null,
    top_card_text_len: top ? txt(top).length : null,
  };

  // Degree: every standalone "1st" / "2nd" / "3rd" / "3rd+" text node in the
  // top card, in page order. Text nodes, not elements, so a visible label and
  // its screen-reader twin can't merge into one string that matches nothing.
  out.degree = null; out.degree_labels = [];
  if (top) {
    const walker = document.createTreeWalker(top, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode()) && out.degree_labels.length < 6) {
      const t = (node.nodeValue || '').trim();
      const m = t.match(/^[·•\s]*(1st|2nd|3rd\+?)[·•\s]*$/i)
             || t.match(/^(1st|2nd|3rd\+?)\s+degree\s+connection$/i);
      if (m) out.degree_labels.push(m[1].toLowerCase());
    }
    out.degree = out.degree_labels[0] || null;
  }

  // Location: the top-card line that sits in front of the "Contact info" link.
  out.location = null;
  const contact = top && top.querySelector('a[href*="contact-info"], a[id*="contact-info"]');
  const sep = s => /^[·•|\s]*$/.test(s);
  let box = contact;
  for (let lvl = 0; box && lvl < 4 && out.location === null; lvl++) {
    box = box.parentElement;
    if (!box || box === top.parentElement) break;
    const lines = (box.innerText || box.textContent || '').split('\n').map(l => l.trim());
    const idx = lines.findIndex(l => /contact info/i.test(l));
    if (idx < 0) continue;
    const head = lines[idx].replace(/contact info/i, '').replace(/[·•|\s]+$/, '').trim();
    if (head) { out.location = head; break; }
    for (let j = idx - 1; j >= 0; j--) {
      const l = lines[j].replace(/^[·•|\s]+|[·•|\s]+$/g, '');
      if (sep(lines[j]) || !l) continue;
      if (l.length <= 100 && !/^(1st|2nd|3rd\+?)$/i.test(l)) out.location = l;
      break;
    }
  }

  // Connection / follower counts and the mutual-connections line.
  out.connections = null; out.connections_plus = null;
  out.followers = null; out.mutual_text = null;
  for (const el of main.querySelectorAll('a, span, p, li, div')) {
    if (el.children.length > 3) continue;
    const t = txt(el);
    if (!t || t.length > 200) continue;
    if (out.connections === null && !/mutual/i.test(t)) {
      const m = t.match(/^([\d,]+)(\+?)\s*connections?$/i);
      if (m) { out.connections = m[1]; out.connections_plus = m[2] === '+'; }
    }
    if (out.followers === null) {
      const m = t.match(/^([\d.,]+\s*[KkMm]?)\s+followers?$/i);
      if (m) out.followers = m[1];
    }
    if (out.mutual_text === null && /mutual connection/i.test(t)) out.mutual_text = t;
  }

  // Activity: newest timestamp label ("3d", "2w", "5mo", "1yr") in the Activity card.
  const act = sections['Activity'];
  out.activity_section = !!act;
  out.activity_ages = [];
  out.activity_empty_text = false;
  if (act) {
    const at = txt(act);
    out.activity_empty_text = /hasn.t posted|no recent activity|hasn.t (been active|shared)/i.test(at);
    const re = /(?:^|\s)(\d{1,3})\s?(mo|yr|w|d|h|m)\b\s*[·•]/g;
    let m; let n = 0;
    while ((m = re.exec(at)) && n < 20) { out.activity_ages.push(m[1] + m[2]); n++; }
  }

  out.about_section = 'About' in sections;
  out.featured_section = 'Featured' in sections;

  // Tenure of the first (current) experience entry, e.g. "2 yrs 3 mos".
  out.current_role_tenure = null;
  const exp = sections['Experience'];
  if (exp) {
    const first = exp.querySelector('li');
    const m = txt(first).match(/(\d+\s+yrs?(?:\s+\d+\s+mos?)?|\d+\s+mos?|less than a year)/i);
    if (m) out.current_role_tenure = m[1];
  }
  return out;
}
"""

_AGE_UNITS = {"m": 1 / 1440, "h": 1 / 24, "d": 1, "w": 7, "mo": 30, "yr": 365}


def _age_days(label: str) -> Optional[float]:
    m = re.match(r"^(\d+)(mo|yr|w|d|h|m)$", label)
    return int(m.group(1)) * _AGE_UNITS[m.group(2)] if m else None


def _parse_count(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    s = raw.replace(",", "").strip().lower()
    try:
        if s.endswith("k"):
            return int(float(s[:-1]) * 1000)
        if s.endswith("m"):
            return int(float(s[:-1]) * 1_000_000)
        return int(float(s))
    except ValueError:
        return None


def _mutual_count(text: Optional[str]) -> Optional[int]:
    """'A is a mutual connection' -> 1, 'A and B are ...' -> 2, 'A, B and 12 other ...' -> 14."""
    if not text:
        return None
    m = re.search(r"and\s+([\d,]+)\s+other\s+mutual", text, re.I)
    if m:
        head = text[: m.start()]
        names = len([p for p in head.split(",") if p.strip()])
        return int(m.group(1).replace(",", "")) + max(names, 1)
    if re.search(r"\band\b.+\bare mutual connections\b", text, re.I):
        return 2
    if re.search(r"\bis a mutual connection\b", text, re.I):
        return 1
    m = re.search(r"([\d,]+)\s+mutual connections?", text, re.I)
    return int(m.group(1).replace(",", "")) if m else None

_US_STATES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut",
    "delaware", "florida", "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa",
    "kansas", "kentucky", "louisiana", "maine", "maryland", "massachusetts", "michigan",
    "minnesota", "mississippi", "missouri", "montana", "nebraska", "nevada", "new hampshire",
    "new jersey", "new mexico", "new york", "north carolina", "north dakota", "ohio",
    "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina", "south dakota",
    "tennessee", "texas", "utah", "vermont", "virginia", "washington", "west virginia",
    "wisconsin", "wyoming", "district of columbia",
}
_CA_PROVINCES = {
    "ontario", "quebec", "québec", "british columbia", "alberta", "manitoba", "saskatchewan",
    "nova scotia", "new brunswick", "newfoundland and labrador", "prince edward island",
}
_UK_NATIONS = {"england", "scotland", "wales", "northern ireland"}
_COUNTRY_ALIASES = {
    "usa": "United States", "us": "United States", "united states of america": "United States",
    "uk": "United Kingdom", "uae": "United Arab Emirates",
}
_COUNTRIES = {
    c.strip() for c in """
afghanistan|albania|algeria|andorra|angola|argentina|armenia|australia|austria|azerbaijan|bahamas|
bahrain|bangladesh|barbados|belarus|belgium|belize|benin|bhutan|bolivia|bosnia and herzegovina|
botswana|brazil|brunei|bulgaria|burkina faso|burundi|cambodia|cameroon|canada|cape verde|chad|chile|
china|colombia|costa rica|croatia|cuba|cyprus|czechia|czech republic|denmark|djibouti|
dominican republic|ecuador|egypt|el salvador|estonia|eswatini|ethiopia|fiji|finland|france|gabon|
gambia|germany|ghana|greece|guatemala|guinea|guyana|haiti|honduras|hong kong|hungary|iceland|
india|indonesia|iran|iraq|ireland|israel|italy|ivory coast|côte d'ivoire|jamaica|japan|jordan|
kazakhstan|kenya|kosovo|kuwait|kyrgyzstan|laos|latvia|lebanon|lesotho|liberia|libya|liechtenstein|
lithuania|luxembourg|macao|madagascar|malawi|malaysia|maldives|mali|malta|mauritania|mauritius|mexico|
moldova|monaco|mongolia|montenegro|morocco|mozambique|myanmar|namibia|nepal|netherlands|new zealand|
nicaragua|niger|nigeria|north macedonia|norway|oman|pakistan|palestine|panama|papua new guinea|
paraguay|peru|philippines|poland|portugal|puerto rico|qatar|romania|russia|rwanda|saudi arabia|
senegal|serbia|seychelles|sierra leone|singapore|slovakia|slovenia|somalia|south africa|south korea|
spain|sri lanka|sudan|suriname|sweden|switzerland|syria|taiwan|tajikistan|tanzania|thailand|togo|
trinidad and tobago|tunisia|türkiye|turkey|turkmenistan|uganda|ukraine|united arab emirates|
united kingdom|united states|uruguay|uzbekistan|venezuela|vietnam|yemen|zambia|zimbabwe
""".replace("\n", "").split("|")
}
# Metro labels LinkedIn shows without a country (most common ones only).
_METRO_COUNTRY = {
    "san francisco bay area": "United States", "new york city metropolitan area": "United States",
    "greater boston": "United States", "los angeles metropolitan area": "United States",
    "greater chicago area": "United States", "greater seattle area": "United States",
    "dallas-fort worth metroplex": "United States", "washington dc-baltimore area": "United States",
    "atlanta metropolitan area": "United States", "greater houston": "United States",
    "miami-fort lauderdale area": "United States", "denver metropolitan area": "United States",
    "austin, texas metropolitan area": "United States", "greater philadelphia": "United States",
    "greater toronto area": "Canada", "greater montreal metropolitan area": "Canada",
    "greater vancouver metropolitan area": "Canada", "greater calgary metropolitan area": "Canada",
    "greater london": "United Kingdom", "greater manchester": "United Kingdom",
    "greater sydney area": "Australia", "greater melbourne area": "Australia",
    "greater paris metropolitan region": "France", "greater munich metropolitan area": "Germany",
    "berlin metropolitan area": "Germany", "greater madrid metropolitan area": "Spain",
    "greater barcelona metropolitan area": "Spain", "greater dublin": "Ireland",
    "amsterdam area": "Netherlands", "dubai, united arab emirates": "United Arab Emirates",
}


def _country_guess(location: Optional[str]) -> Optional[str]:
    """Best-effort country from a LinkedIn location string. None when unsure."""
    if not location:
        return None
    loc = re.sub(r"\s+", " ", location).strip()
    low = loc.lower()
    if low in _METRO_COUNTRY:
        return _METRO_COUNTRY[low]
    parts = [p.strip() for p in loc.split(",") if p.strip()]
    if not parts:
        return None
    last = parts[-1]
    key = last.lower()
    if key in _COUNTRY_ALIASES:
        return _COUNTRY_ALIASES[key]
    if key == "georgia":
        return None  # US state or the country: can't tell without more context
    if key in _US_STATES:
        return "United States"
    if key in _CA_PROVINCES:
        return "Canada"
    if key in _UK_NATIONS:
        return "United Kingdom"
    if len(parts) == 1:
        # A bare label is only trusted when it names a country; otherwise it is
        # an unmapped metro or a company name read from the top card.
        return last if key in _COUNTRIES else None
    return last


def _tenure_months(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    if "less than" in raw.lower():
        return 0
    yrs = re.search(r"(\d+)\s+yr", raw)
    mos = re.search(r"(\d+)\s+mo", raw)
    return (int(yrs.group(1)) * 12 if yrs else 0) + (int(mos.group(1)) if mos else 0)


def _degree(labels: list, mutuals: Optional[int]) -> Optional[str]:
    """Connection degree of a profile we just sent an invite to (or skipped).

    The live top card shows a "1st" label on almost every 2nd-degree profile
    (180 of 193 rows with mutuals in v1), so the raw label is not trusted:
    mutual connections only exist at 2nd degree, and an invite target is never
    1st. A lone "1st" with no mutuals is unknown, not guessed.
    """
    if mutuals:
        return "2nd"
    for label in labels:
        if label in ("2nd", "3rd", "3rd+"):
            return "3rd" if label.startswith("3rd") else label
    return None


def summarize(raw: dict) -> dict:
    """Turn the raw DOM read into stored signals. Pure, unit-testable."""
    ages = [a for a in (_age_days(x) for x in raw.get("activity_ages") or []) if a is not None]
    return {
        "v": SIGNALS_VERSION,
        "degree": _degree(raw.get("degree_labels") or ([raw["degree"]] if raw.get("degree") else []),
                          _mutual_count(raw.get("mutual_text"))),
        "degree_label": raw.get("degree"),
        "degree_labels": raw.get("degree_labels"),
        "top_card_found": raw.get("top_card_found"),
        "top_card_method": raw.get("top_card_method"),
        "layout": raw.get("layout"),
        "location": raw.get("location"),
        "country_guess": _country_guess(raw.get("location")),
        "mutual_connections": _mutual_count(raw.get("mutual_text")),
        "connections": _parse_count(raw.get("connections")),
        "connections_plus": raw.get("connections_plus"),
        "followers": _parse_count(raw.get("followers")),
        "activity_section": raw.get("activity_section"),
        "activity_newest_days": round(min(ages), 2) if ages else None,
        "activity_items_seen": len(ages),
        "activity_empty_text": raw.get("activity_empty_text"),
        "about_section": raw.get("about_section"),
        "featured_section": raw.get("featured_section"),
        "current_role_months": _tenure_months(raw.get("current_role_tenure")),
        "sections": raw.get("sections") or [],
    }


def _slug(url: str) -> str:
    m = re.search(r"linkedin\.com/in/([^/?#]+)", unquote(url or ""), re.I)
    return m.group(1).lower().rstrip("/") if m else ""


async def capture(page: Page, profile_url: str, timeout: float = 3.0) -> Optional[dict]:
    """Read signals if the page is still on this lead's profile; None otherwise. Never raises."""
    try:
        want = _slug(profile_url)
        if not want or _slug(page.url) != want:
            return None
        raw = await asyncio.wait_for(page.evaluate(_JS), timeout=timeout)
        return summarize(raw or {})
    except Exception as e:  # observation only: must never affect the invite flow
        logger.debug("profile_signals.capture_failed", error=str(e)[:200])
        return None
