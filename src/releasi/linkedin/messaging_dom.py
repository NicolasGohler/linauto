"""DOM helpers for the LinkedIn messaging page, old and new UI.

LinkedIn moved messaging to a new UI on 2026-12-02 for our account:

* ``/messaging/compose/?recipient=<URN>`` now redirects to
  ``/messaging/thread/new/?recipientUrns=List(<URN>)``, even when a thread exists.
* The ``.msg-form`` / ``.msg-s-event-listitem`` classes are gone; class names are
  hashed and change between builds, so nothing here relies on them.
* The input is a tiptap/ProseMirror ``div[contenteditable][role=textbox]``.
* Send is a plain ``<button type="button">Send</button>``, disabled until text is typed.
* Every message has a ``button[aria-label="Show message actions for the message
  from <Sender>: <text>"]``. That label is the stable hook for who sent what.

Each helper understands both UIs so a rollback by LinkedIn does not break sending.
"""
from __future__ import annotations

import re
from typing import Optional

# Message-actions buttons in the new UI, one per message.
_ACTIONS_PREFIX = "Show message actions for the message from "

# Wait target after opening the compose URL: old form or new editor.
COMPOSE_READY_SELECTOR = (
    '.msg-form, div[contenteditable="true"][role="textbox"]'
)

# Wait target for prior messages to render: old bubbles or new action buttons.
THREAD_MESSAGES_SELECTOR = (
    f'.msg-s-event-listitem, button[aria-label^="{_ACTIONS_PREFIX}"]'
)

# Attribute set on the send button we located, so Playwright can target it.
SEND_MARK_ATTR = "data-releasi-send"
SEND_MARK_SELECTOR = f'button[{SEND_MARK_ATTR}="1"]'


_CONVERSATION_STATE_JS = r"""
(recipientUrn) => {
  // ── Old UI: BEM modifier on inbound list items ──
  const oldItems = document.querySelectorAll('.msg-s-event-listitem');
  if (oldItems.length) {
    for (const item of oldItems) {
      for (const cls of item.classList) {
        if (cls.includes('--other') || cls.includes('-incoming') || cls.includes('-received')) {
          return {state: 'has_reply', senders: [], recipient: null, ui: 'old'};
        }
      }
    }
    return {state: 'sent_only', senders: [], recipient: null, ui: 'old'};
  }

  // ── New UI: sender name is in each message's action-button label ──
  const PREFIX = 'Show message actions for the message from ';
  const senders = [];
  document.querySelectorAll('button[aria-label^="' + PREFIX + '"]').forEach(b => {
    const rest = (b.getAttribute('aria-label') || '').slice(PREFIX.length);
    const i = rest.indexOf(':');
    senders.push((i >= 0 ? rest.slice(0, i) : rest).trim());
  });
  if (!senders.length) return {state: 'fresh', senders: [], recipient: null, ui: 'new'};

  // 1:1 thread: two different sender names means both sides wrote, whatever
  // the header says (covers display-name variants like "Marc I.").
  const distinct = new Set(senders.map(s => s.toLowerCase().replace(/\s+/g, ' ').trim()));
  if (distinct.size > 1) return {state: 'has_reply', senders, recipient: null, ui: 'new'};

  // Recipient name: the thread header links to /in/<recipient URN>/.
  let recipient = null;
  if (recipientUrn) {
    for (const a of document.querySelectorAll('a[href*="/in/"]')) {
      if (!(a.getAttribute('href') || '').includes('/in/' + recipientUrn)) continue;
      const t = (a.innerText || '').trim().split('\n')[0].trim();
      if (t) { recipient = t; break; }
    }
  }
  if (!recipient) return {state: 'unknown', senders, recipient: null, ui: 'new'};

  const norm = s => s.toLowerCase().replace(/\s+/g, ' ').trim();
  const r = norm(recipient);
  const fromThem = senders.some(s => {
    const n = norm(s);
    return n === r || n.startsWith(r + ' ') || n.startsWith(r + ',') || r.startsWith(n + ' ');
  });
  return {state: fromThem ? 'has_reply' : 'sent_only', senders, recipient, ui: 'new'};
}
"""


_MARK_SEND_BUTTON_JS = r"""
(attr) => {
  document.querySelectorAll('[' + attr + ']').forEach(e => e.removeAttribute(attr));
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const isSend = b => (b.innerText || '').trim().toLowerCase() === 'send' ||
                      (b.getAttribute('aria-label') || '').trim().toLowerCase() === 'send';
  const editors = Array.from(document.querySelectorAll('div[contenteditable="true"][role="textbox"]')).filter(vis);
  const ed = editors[0];
  if (!ed) return false;
  // Climb from the editor until a container holds exactly one visible Send button.
  let el = ed;
  for (let i = 0; i < 10 && el.parentElement; i++) {
    el = el.parentElement;
    const btns = Array.from(el.querySelectorAll('button')).filter(b => vis(b) && isSend(b));
    if (btns.length === 1) { btns[0].setAttribute(attr, '1'); return true; }
    if (btns.length > 1) return false;  // ambiguous: do not guess
  }
  return false;
}
"""


_COUNT_MESSAGE_JS = r"""
(snippet) => {
  const norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const want = norm(snippet);
  if (!want) return 0;
  let n = 0;
  const PREFIX = 'Show message actions for the message from ';
  document.querySelectorAll('button[aria-label^="' + PREFIX + '"]').forEach(b => {
    if (norm(b.getAttribute('aria-label')).includes(want)) n++;
  });
  document.querySelectorAll('.msg-s-event-listitem').forEach(b => {
    if (norm(b.innerText).includes(want)) n++;
  });
  return n;
}
"""


def normalize_text(text: str) -> str:
    """Collapse all whitespace (incl. NBSP and newlines) for typed-vs-intended checks."""
    return re.sub(r"\s+", " ", (text or "").replace("​", "")).strip()


def message_snippet(message: str, length: int = 60) -> str:
    """First characters of the message, whitespace collapsed, for bubble matching."""
    return re.sub(r"\s+", " ", message or "").strip()[:length]


def is_compose_url(url: str) -> bool:
    """True while the page is still on a not-yet-sent compose view (old or new UI)."""
    u = (url or "").lower()
    return "messaging/compose" in u or "messaging/thread/new" in u


async def conversation_state(page, recipient_urn: Optional[str]) -> dict:
    """Return ``{"state": "fresh"|"sent_only"|"has_reply"|"unknown", ...}``."""
    return await page.evaluate(_CONVERSATION_STATE_JS, recipient_urn)


async def mark_send_button(page) -> bool:
    """Tag the composer's Send button with SEND_MARK_ATTR. False if not found or ambiguous."""
    return bool(await page.evaluate(_MARK_SEND_BUTTON_JS, SEND_MARK_ATTR))


async def count_message(page, snippet: str) -> int:
    """How many rendered messages contain ``snippet``."""
    try:
        return int(await page.evaluate(_COUNT_MESSAGE_JS, snippet))
    except Exception:
        return 0
