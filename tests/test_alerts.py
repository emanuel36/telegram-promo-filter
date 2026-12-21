from datetime import datetime, timedelta, timezone

from promo_filter.alerts import Deduper, format_alert, is_recent, message_link
from promo_filter.matching import parse_rule


def test_public_channel_link():
    assert message_link("promos", 123, 45) == "https://t.me/promos/45"


def test_private_channel_link_accepts_both_id_forms():
    assert message_link(None, -1001234567890, 45) == "https://t.me/c/1234567890/45"
    assert message_link(None, 1234567890, 45) == "https://t.me/c/1234567890/45"


def test_deduper_window():
    now = [0.0]
    dedup = Deduper(window_s=600, clock=lambda: now[0])
    assert dedup.is_duplicate("SSD 1TB por R$ 299") is False
    now[0] = 60
    assert dedup.is_duplicate("ssd 1tb por r$ 299") is True
    now[0] = 661
    assert dedup.is_duplicate("SSD 1TB por R$ 299") is False


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def test_format_alert_fills_limit_and_keeps_link():
    rule = parse_rule("ssd -usado")
    alert = format_alert("Promos Tech", rule, "x" * 2000, "https://t.me/promos/45", limit=1024)
    assert alert.startswith("🔔 ssd -usado — Promos Tech\n\n")
    assert alert.endswith("…\n\nhttps://t.me/promos/45")
    assert _utf16_len(alert) == 1024


def test_format_alert_counts_emoji_as_telegram_does():
    alert = format_alert("C", parse_rule("ssd"), "🔥" * 600, "L", limit=1024)
    assert _utf16_len(alert) <= 1024
    assert alert.endswith("…\n\nL")


def test_format_alert_keeps_text_that_fits():
    text = "y" * 900
    alert = format_alert("C", parse_rule("ssd"), text, "L", limit=1024)
    assert alert == f"🔔 ssd — C\n\n{text}\n\nL"


def test_format_alert_text_only_limit_is_4096():
    alert = format_alert("C", parse_rule("ssd"), "z" * 5000, "L")
    assert _utf16_len(alert) == 4096


def test_deduper_forget_allows_retry():
    dedup = Deduper(window_s=600, clock=lambda: 0.0)
    assert dedup.is_duplicate("SSD") is False
    dedup.forget("ssd")
    assert dedup.is_duplicate("SSD") is False


def test_is_recent_uses_24h_limit():
    now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    assert is_recent(now - timedelta(hours=23, minutes=59), now) is True
    assert is_recent(now - timedelta(hours=24, minutes=1), now) is False
