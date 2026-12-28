import html
import re
from datetime import datetime, timedelta, timezone

from promo_filter.alerts import format_alert, is_recent, message_link
from promo_filter.matching import parse_rule


def test_public_channel_link():
    assert message_link("promos", 123, 45) == "https://t.me/promos/45"


def test_private_channel_link_accepts_both_id_forms():
    assert message_link(None, -1001234567890, 45) == "https://t.me/c/1234567890/45"
    assert message_link(None, 1234567890, 45) == "https://t.me/c/1234567890/45"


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


def test_is_recent_uses_24h_limit():
    now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    assert is_recent(now - timedelta(hours=23, minutes=59), now) is True
    assert is_recent(now - timedelta(hours=24, minutes=1), now) is False


def _plain(alert: str) -> str:
    return html.unescape(re.sub(r"</?code>", "", alert))


def test_format_alert_shows_coupons_first_and_marks_them():
    text = "Use o cupom MELI20 e CORRE15"
    alert = format_alert("C", parse_rule("ssd"), text, "L", coupons=["MELI20", "CORRE15"])
    assert alert == (
        "🎟 <code>MELI20</code>  <code>CORRE15</code>\n\n🔔 ssd — C\n\n"
        "Use o cupom <code>MELI20</code> e <code>CORRE15</code>\n\nL"
    )


def test_format_alert_escapes_html():
    alert = format_alert("A&B", parse_rule("ssd"), "SSD <1TB> & frete", "L")
    assert alert == "🔔 ssd — A&amp;B\n\nSSD &lt;1TB&gt; &amp; frete\n\nL"


def test_format_alert_limit_counts_visible_text_only():
    coupons = ["MELI20"]
    alert = format_alert("C", parse_rule("ssd"), "MELI20 " * 400, "L", limit=1024, coupons=coupons)
    assert _utf16_len(_plain(alert)) <= 1024
    assert alert.endswith("…\n\nL")
