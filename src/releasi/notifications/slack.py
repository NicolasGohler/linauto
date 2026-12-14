"""Slack notifications — direct internet, never routed through proxy.

Default destination for Linauto alerts (scheduler watchdogs, daily recaps,
session/limit problems, withdrawal issues) is the ``slack_alerts_channel``
in settings.yaml (#linauto). The bot token is ``slack_bot_token`` when set,
otherwise the Releasi workspace bot token kept under ``fundraising`` in the
same file, so a token rotation there covers every Linauto notifier. Both are
re-read from the file on each call: rotating the token needs no restart.
"""
from __future__ import annotations

import structlog
import httpx
from typing import Optional
from releasi.config import get_settings

logger = structlog.get_logger()


def _settings_file() -> dict:
    """Raw settings.yaml (empty dict when missing or unreadable)."""
    try:
        import yaml
        from releasi.config import _find_settings_file

        path = _find_settings_file()
        if path is None:
            return {}
        with open(path) as fh:
            return yaml.safe_load(fh) or {}
    except Exception as e:  # never let a config read break the caller
        logger.warning("slack.settings_read_failed", error=str(e)[:200])
        return {}


def default_token() -> str:
    settings = get_settings()
    if settings.slack_bot_token:
        return settings.slack_bot_token
    raw = _settings_file()
    return raw.get("slack_bot_token") or (raw.get("fundraising") or {}).get("slack_bot_token") or ""


def default_channel() -> str:
    return _settings_file().get("slack_alerts_channel") or get_settings().slack_user_id


async def notify(text: str, *, bot_token: Optional[str] = None, channel: Optional[str] = None) -> bool:
    """Send to the Linauto alerts channel, or an explicitly supplied destination."""
    token = bot_token if bot_token is not None else default_token()
    destination = channel if channel is not None else default_channel()
    if not token or not destination:
        logger.warning("slack.not_configured", has_token=bool(token), has_destination=bool(destination))
        return False
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                "https://slack.com/api/chat.postMessage",
                headers={"Authorization": f"Bearer {token}"},
                json={"channel": destination, "text": text},
            )
            data = resp.json()
            if not data.get("ok"):
                logger.warning("slack.notify_failed", error=data.get("error"))
                return False
            return True
    except Exception as e:
        logger.warning("slack.notify_error", error=str(e))
        return False
