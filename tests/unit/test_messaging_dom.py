"""New LinkedIn messaging UI (2026-12-02): reply detection, Send button, bubble count.

Synthetic HTML mirrors the structure captured from the live page on 2026-12-03
(hashed classes, tiptap editor, plain Send button, per-message action buttons).
Runs in headless Chromium against local HTML (no network); skips if no browser.
"""
from __future__ import annotations

import pytest

from releasi.linkedin import messaging_dom as md

playwright_api = pytest.importorskip("playwright.async_api")

URN = "ACoAAAtestRecipient"
ME = "ACoAAAtestMe"


def _msg(sender: str, sender_urn: str, text: str) -> str:
    return f"""
<div class="x1 x2" role="listitem">
  <a class="ifxa" href="https://www.linkedin.com/in/{sender_urn}/"><img alt="View {sender}’s profile"></a>
  <p class="ifxb"><span><a class="ifxc" href="https://www.linkedin.com/in/{sender_urn}/">{sender}</a></span></p>
  <p class="ifxd">9:09 AM</p>
  <p class="ifxe">{text}</p>
  <button type="button" aria-label="Show message actions for the message from {sender}: {text}">
    <span>Show message actions</span></button>
</div>"""


def page_html(messages: str = "", header_name: str = "Marc Irisson", extra: str = "") -> str:
    return f"""<html><body>
<div class="thread">
  <div class="hdr"><a href="https://www.linkedin.com/in/{URN}/">{header_name}<span> </span>
     <span role="img" aria-label="Premium"></span></a><p>Partner Tech</p></div>
  <div class="hdr2"><a class="big" href="https://www.linkedin.com/in/{URN}/">{header_name}<span> </span></a></div>
  <div class="list">{messages}</div>
  <div class="composer">
    <div class="wrap"><div contenteditable="true" role="textbox" aria-label="Write a message…"
         class="tiptap ProseMirror ifxk0s" style="min-height:40px;width:400px"><p><br></p></div></div>
    <div class="footer">
      <button type="button" aria-label="Attach an image" style="width:20px;height:20px"></button>
      <button type="button" aria-label="Send a document" style="width:20px;height:20px"></button>
      <button type="button" aria-label="Send a GIF" style="width:20px;height:20px"></button>
      <button type="button" id="send" disabled style="width:60px;height:30px">Send</button>
    </div>
  </div>
  {extra}
</div>
<script>(() => {{
  const ed = document.querySelector('[contenteditable]');
  const send = document.getElementById('send');
  ed.addEventListener('input', () => {{ send.disabled = !ed.innerText.trim(); }});
  send.addEventListener('click', () => {{
    const t = ed.innerText.trim();
    const d = document.createElement('div');
    d.setAttribute('role', 'listitem');
    d.innerHTML = '<button type="button"></button>';
    d.firstChild.setAttribute('aria-label', 'Show message actions for the message from Nicolas Goehler: ' + t);
    document.querySelector('.list').appendChild(d);
    ed.innerHTML = '<p><br></p>';
    send.disabled = true;
  }});
}})();</script>
</body></html>"""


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
async def test_fresh_thread(page):
    await page.set_content(page_html())
    assert (await md.conversation_state(page, URN))["state"] == "fresh"


@pytest.mark.asyncio(loop_scope="module")
async def test_sent_only_when_all_messages_are_ours(page):
    await page.set_content(page_html(_msg("Nicolas Goehler", ME, "Bonjour Marc, ravi d'être connecté")))
    st = await md.conversation_state(page, URN)
    assert st["state"] == "sent_only"
    assert st["recipient"] == "Marc Irisson"
    assert st["senders"] == ["Nicolas Goehler"]


@pytest.mark.asyncio(loop_scope="module")
async def test_has_reply_when_recipient_sent_a_message(page):
    msgs = _msg("Nicolas Goehler", ME, "Bonjour Marc") + _msg("Marc Irisson", URN, "Merci, pas intéressé")
    await page.set_content(page_html(msgs))
    assert (await md.conversation_state(page, URN))["state"] == "has_reply"


@pytest.mark.asyncio(loop_scope="module")
async def test_has_reply_when_only_they_wrote(page):
    await page.set_content(page_html(_msg("Marc Irisson", URN, "Hello")))
    assert (await md.conversation_state(page, URN))["state"] == "has_reply"


@pytest.mark.asyncio(loop_scope="module")
async def test_has_reply_with_credential_suffix_on_sender(page):
    await page.set_content(page_html(_msg("Marc Irisson, CFA", URN, "Hello"), header_name="Marc Irisson"))
    assert (await md.conversation_state(page, URN))["state"] == "has_reply"


@pytest.mark.asyncio(loop_scope="module")
async def test_unknown_when_header_missing(page):
    await page.set_content(page_html(_msg("Someone Else", "ACoAAAother", "Hi")))
    assert (await md.conversation_state(page, "ACoAAAnotOnPage"))["state"] == "unknown"


@pytest.mark.asyncio(loop_scope="module")
async def test_old_ui_still_classified(page):
    await page.set_content(
        '<div class="msg-s-event-listitem">mine</div>'
        '<div class="msg-s-event-listitem msg-s-event-listitem--other">theirs</div>')
    assert (await md.conversation_state(page, URN))["state"] == "has_reply"
    await page.set_content('<div class="msg-s-event-listitem">mine</div>')
    assert (await md.conversation_state(page, URN))["state"] == "sent_only"


@pytest.mark.asyncio(loop_scope="module")
async def test_mark_send_button_picks_send_not_send_a_document(page):
    await page.set_content(page_html())
    assert await md.mark_send_button(page) is True
    assert await page.get_attribute(md.SEND_MARK_SELECTOR, "id") == "send"
    assert await page.locator(md.SEND_MARK_SELECTOR).count() == 1


@pytest.mark.asyncio(loop_scope="module")
async def test_mark_send_button_refuses_ambiguous_container(page):
    # A second visible Send button in the same container: do not guess.
    await page.set_content(page_html().replace(
        '<div class="footer">', '<div class="footer"><button style="width:60px;height:30px">Send</button>'))
    assert await md.mark_send_button(page) is False


@pytest.mark.asyncio(loop_scope="module")
async def test_mark_send_button_false_without_editor(page):
    await page.set_content("<button>Send</button>")
    assert await md.mark_send_button(page) is False


@pytest.mark.asyncio(loop_scope="module")
async def test_type_click_and_bubble_count(page):
    """End-to-end on the fixture: typed text enables Send, click adds our bubble."""
    msg = "Merci pour la connexion Marc, une question rapide sur Translink"
    await page.set_content(page_html(_msg("Nicolas Goehler", ME, "Bonjour Marc")))
    snip = md.message_snippet(msg)
    assert await md.count_message(page, snip) == 0
    ed = page.locator('[contenteditable="true"]').first
    await ed.click()
    await ed.type(msg)
    assert await md.mark_send_button(page)
    await page.locator(md.SEND_MARK_SELECTOR).click(timeout=2000)
    assert await md.count_message(page, snip) == 1
    assert (await ed.inner_text()).strip() == ""


def test_is_compose_url():
    assert md.is_compose_url("https://www.linkedin.com/messaging/compose/?recipient=x")
    assert md.is_compose_url("https://www.linkedin.com/messaging/thread/new/?recipientUrns=List%28x%29")
    assert not md.is_compose_url("https://www.linkedin.com/messaging/thread/2-abc==/")


def test_message_snippet_collapses_whitespace():
    assert md.message_snippet("Hi  there\nMarc", 8) == "Hi there"


# ── send_message end-to-end on the fixture (LinkedIn URLs served locally) ──

from releasi.linkedin.actions import ActionStatus, LinkedInActions  # noqa: E402
from releasi.linkedin.navigator import NavigationResult  # noqa: E402

PROFILE = "https://www.linkedin.com/in/marcirisson"
NEW_THREAD = f"/messaging/thread/new/?recipientUrns=List%28{URN}%29"


class _FastDelay:
    async def micro_delay(self, *a, **k):
        return None

    async def type_text(self, el, text):
        await el.type(text)


class _FakeNav:
    def __init__(self, page):
        self.page = page

    async def go_to_profile(self, url):
        await self.page.goto(PROFILE)
        return NavigationResult(success=True, url=url)


async def _actions_for(page, thread_html: str) -> LinkedInActions:
    profile = (f'<html><body><a href="/messaging/compose/?recipient={URN}">Message</a></body></html>')
    # The compose URL lands on /messaging/thread/new/ like the live site.
    compose = thread_html.replace(
        "<body>", f"<body><script>history.replaceState(null, '', '{NEW_THREAD}');</script>", 1)

    async def handler(route):
        url = route.request.url
        body = profile if "/in/" in url else compose
        await route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)

    await page.context.unroute("**/*")
    await page.context.route("https://www.linkedin.com/**", handler)
    a = LinkedInActions(page)
    a.navigator = _FakeNav(page)
    a.delay = _FastDelay()
    return a


@pytest.mark.asyncio(loop_scope="module")
async def test_send_message_new_ui_sends_followup_in_sent_only_thread(page):
    a = await _actions_for(page, page_html(_msg("Nicolas Goehler", ME, "Bonjour Marc")))
    msg = "Petite question sur vos mandats tech cette année, Marc"
    res = await a.send_message(PROFILE, msg, conversation_routing="reply_only")
    assert res.status == ActionStatus.SUCCESS, res
    assert await md.count_message(page, md.message_snippet(msg)) == 1


@pytest.mark.asyncio(loop_scope="module")
async def test_send_message_new_ui_skips_when_they_replied(page):
    msgs = _msg("Nicolas Goehler", ME, "Bonjour Marc") + _msg("Marc Irisson", URN, "Trop cher pour nous")
    a = await _actions_for(page, page_html(msgs))
    res = await a.send_message(PROFILE, "Relance", conversation_routing="reply_only")
    assert res.status == ActionStatus.SKIPPED
    assert res.reason == "existing_conversation_replied"
    assert await md.count_message(page, "Relance") == 0


@pytest.mark.asyncio(loop_scope="module")
async def test_send_message_new_ui_fresh_thread(page):
    a = await _actions_for(page, page_html())
    res = await a.send_message(PROFILE, "Bonjour Marc, ravi d'être connecté")
    assert res.status == ActionStatus.SUCCESS, res


@pytest.mark.asyncio(loop_scope="module")
async def test_send_message_new_ui_unverified_when_click_does_nothing(page):
    # Send enables but the click handler is gone: nothing is posted, text stays.
    html = page_html().replace("send.addEventListener('click'", "send.addEventListener('noop'")
    a = await _actions_for(page, html)
    res = await a.send_message(PROFILE, "Bonjour Marc")
    # Being on /messaging/thread/new/ must NOT count as a successful send.
    assert res.status == ActionStatus.ERROR
    assert res.reason == "message_send_unverified"


@pytest.mark.asyncio(loop_scope="module")
async def test_send_message_clears_restored_draft_and_sends_exact_text(page):
    html = page_html(_msg("Nicolas Goehler", ME, "Bonjour Marc")).replace(
        "<p><br></p></div></div>", "<p>Petite question sur vos</p></div></div>", 1)
    a = await _actions_for(page, html)
    msg = "Petite question sur vos mandats tech cette année, Marc"
    res = await a.send_message(PROFILE, msg, conversation_routing="reply_only")
    assert res.status == ActionStatus.SUCCESS, res
    labels = await page.eval_on_selector_all(
        'button[aria-label^="Show message actions"]', "els => els.map(e => e.getAttribute('aria-label'))")
    assert labels[-1] == "Show message actions for the message from Nicolas Goehler: " + msg


@pytest.mark.asyncio(loop_scope="module")
async def test_send_message_never_repeats_a_message_already_in_thread(page):
    msg = "Petite question sur vos mandats tech cette année, Marc"
    html = page_html(_msg("Nicolas Goehler", ME, "Bonjour Marc") + _msg("Nicolas Goehler", ME, msg))
    a = await _actions_for(page, html)
    res = await a.send_message(PROFILE, msg, conversation_routing="reply_only")
    assert res.status == ActionStatus.SUCCESS
    assert res.reason == "already_in_thread"
    assert await md.count_message(page, md.message_snippet(msg)) == 1  # still one copy
    assert (await page.locator('[contenteditable="true"]').inner_text()).strip() == ""


@pytest.mark.asyncio(loop_scope="module")
async def test_send_message_refuses_garbled_text(page):
    class _BadTyping(_FastDelay):
        async def type_text(self, el, text):
            await el.type(text[: len(text) // 2])  # simulates dropped keystrokes

    a = await _actions_for(page, page_html())
    a.delay = _BadTyping()
    res = await a.send_message(PROFILE, "Bonjour Marc, ravi d'être connecté")
    assert res.status == ActionStatus.ERROR
    assert res.reason == "message_text_mismatch"
    assert await md.count_message(page, "Bonjour") == 0
    assert (await page.locator('[contenteditable="true"]').inner_text()).strip() == ""


@pytest.mark.asyncio(loop_scope="module")
async def test_has_reply_when_their_display_name_differs_from_header(page):
    msgs = _msg("Nicolas Goehler", ME, "Bonjour Marc") + _msg("Marc I.", URN, "Non merci")
    await page.set_content(page_html(msgs))
    assert (await md.conversation_state(page, URN))["state"] == "has_reply"
