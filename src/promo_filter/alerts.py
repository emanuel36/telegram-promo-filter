"""Alert text and message links."""

import re
from collections.abc import Sequence
from datetime import datetime, timedelta
from html import escape

from promo_filter.matching import Rule

MESSAGE_LIMIT = 4096  # Telegram text message limit
CAPTION_LIMIT = 1024  # Telegram media caption limit
MAX_POST_AGE = timedelta(hours=24)


def message_link(username: str | None, channel_id: int, msg_id: int) -> str:
    """Build a t.me link to a channel post.

    Args:
        username: The channel's public username, or None for a private channel.
        channel_id: The channel id, bare or with the ``-100`` prefix.
        msg_id: The post id.

    Returns:
        A public link, or a ``t.me/c`` link that opens for channel members.
    """
    if username:
        return f"https://t.me/{username}/{msg_id}"
    bare = str(abs(channel_id))
    if channel_id < 0 and bare.startswith("100"):
        bare = bare[3:]
    return f"https://t.me/c/{bare}/{msg_id}"


def utf16_len(text: str) -> int:
    """Length as Telegram counts it (UTF-16 code units; many emoji count as 2)."""
    return len(text.encode("utf-16-le")) // 2


def _truncate(text: str, budget: int) -> str:
    """Cut ``text`` to ``budget`` UTF-16 units, ending with an ellipsis when it was cut."""
    if utf16_len(text) <= budget:
        return text
    out, used = [], 1  # the ellipsis takes one unit
    for char in text:
        size = utf16_len(char)
        if used + size > budget:
            break
        out.append(char)
        used += size
    return "".join(out) + "…"


def _mark_coupons(escaped: str, coupons: Sequence[str]) -> str:
    """Wrap each coupon occurrence in <code>, so a tap in Telegram copies it."""
    for code in coupons:
        pattern = r"(?<![\w-])" + re.escape(escape(code)) + r"(?![\w-])"
        escaped = re.sub(pattern, lambda m: f"<code>{m.group(0)}</code>", escaped)
    return escaped


def format_alert(
    channel: str,
    rule: Rule,
    text: str,
    link: str,
    limit: int = MESSAGE_LIMIT,
    coupons: Sequence[str] = (),
) -> str:
    """Format the alert as Telegram HTML, filling up to ``limit`` with the post text.

    Args:
        channel: Channel title.
        rule: The rule that matched.
        text: The post text.
        link: Link to the post; always kept whole at the end.
        limit: Telegram's limit for the target: MESSAGE_LIMIT, or CAPTION_LIMIT with a photo.
        coupons: Codes to show on the first line and mark in the text, ready to copy.

    Returns:
        The alert in HTML; its visible text is at most ``limit`` UTF-16 units long.
    """
    top = f"🎟 {'  '.join(coupons)}\n\n" if coupons else ""
    head = f"{top}🔔 {rule.raw} — {channel}\n\n"
    tail = f"\n\n{link}"
    budget = max(limit - utf16_len(head) - utf16_len(tail), 1)
    body = _truncate(text.strip(), budget)
    top_html = "🎟 " + "  ".join(f"<code>{escape(c)}</code>" for c in coupons) + "\n\n"
    return (
        (top_html if coupons else "")
        + f"🔔 {escape(rule.raw)} — {escape(channel)}\n\n"
        + _mark_coupons(escape(body), coupons)
        + escape(tail)
    )


def is_recent(posted_at: datetime, now: datetime, max_age: timedelta = MAX_POST_AGE) -> bool:
    """Return True when a post is young enough to alert about (old ones come from catch-up)."""
    return now - posted_at <= max_age
