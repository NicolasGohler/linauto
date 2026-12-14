"""Linauto alerts use the alerts channel and fall back to the workspace bot token."""
from types import SimpleNamespace

from releasi.notifications import slack


def _cfg(monkeypatch, settings_token="", raw=None, user="U_DEFAULT"):
    monkeypatch.setattr(slack, "get_settings", lambda: SimpleNamespace(slack_bot_token=settings_token, slack_user_id=user))
    monkeypatch.setattr(slack, "_settings_file", lambda: raw or {})


def test_token_falls_back_to_fundraising(monkeypatch):
    _cfg(monkeypatch, raw={"fundraising": {"slack_bot_token": "xoxb-new"}})
    assert slack.default_token() == "xoxb-new"


def test_explicit_token_wins(monkeypatch):
    _cfg(monkeypatch, settings_token="xoxb-top", raw={"fundraising": {"slack_bot_token": "xoxb-new"}})
    assert slack.default_token() == "xoxb-top"


def test_alerts_channel_wins_over_user_dm(monkeypatch):
    _cfg(monkeypatch, raw={"slack_alerts_channel": "C_LINAUTO"})
    assert slack.default_channel() == "C_LINAUTO"


def test_channel_defaults_to_user_when_unset(monkeypatch):
    _cfg(monkeypatch, raw={})
    assert slack.default_channel() == "U_DEFAULT"
