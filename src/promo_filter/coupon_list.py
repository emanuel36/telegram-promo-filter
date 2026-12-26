"""Coupons seen in the last 24 hours, kept on disk, and the /cupons reply."""

import json
import logging
import os
import re
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from html import escape, unescape
from pathlib import Path

from promo_filter.alerts import MESSAGE_LIMIT, utf16_len
from promo_filter.coupon_post import anchor, is_coupon_post, read_coupon_post

log = logging.getLogger(__name__)

WINDOW = timedelta(hours=24)
MAX_LISTED = 45  # Telegram drops formatting past 100 entities; each line uses two
OTHER_STORES = "Outras lojas"
_STORES = {
    "Mercado Livre": re.compile(r"(?i)mercado\s*livre|\bmeli\b"),
    "Shopee": re.compile(r"(?i)shopee"),
    "Amazon": re.compile(r"(?i)amazon|amzn"),
    "Magalu": re.compile(r"(?i)magalu|magazine luiza"),
    "AliExpress": re.compile(r"(?i)ali\s*express"),
    "KaBuM": re.compile(r"(?i)kabum"),
}
IGNORED_STORES = frozenset({"KaBuM"})  # their coupon posts are neither sent nor listed


@dataclass(frozen=True)
class SeenCoupon:
    """A coupon code and the last time a channel posted it (aware datetime)."""

    store: str
    code: str
    discount: str
    url: str
    posted_at: datetime


def store_name(title: str, text: str = "") -> str:
    """Return the store named in the post's title, else in its text or links, or OTHER_STORES."""
    for part in (title, text):
        for name, seen in _STORES.items():
            if seen.search(part):
                return name
    return OTHER_STORES


def is_ignored_coupon_post(text: str) -> bool:
    """Return True for a coupon post of a store in ``IGNORED_STORES``."""
    title = text.strip().partition("\n")[0]
    return is_coupon_post(text) and store_name(title, text) in IGNORED_STORES


def coupons_in_post(text: str, codes: Sequence[str], posted_at: datetime) -> list[SeenCoupon]:
    """Read the coupons of a post for which ``is_coupon_post`` holds."""
    title, coupons = read_coupon_post(text, codes)
    store = store_name(title, text)
    return [SeenCoupon(store, c.code, c.discount, c.url, posted_at) for c in coupons]


class CouponHistory:
    """Coupons of the last 24 hours, one entry per store and code.

    Args:
        path: JSON file that keeps the list across restarts.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._seen = {(c.store, c.code): c for c in self._load()}

    def _load(self) -> list[SeenCoupon]:
        try:
            rows = json.loads(self._path.read_text(encoding="utf-8"))
            return [
                SeenCoupon(**{**row, "posted_at": datetime.fromisoformat(row["posted_at"])})
                for row in rows
            ]
        except FileNotFoundError:
            return []
        except (ValueError, KeyError, TypeError):
            log.warning("lista de cupons ilegível; começando vazia")
            return []

    def add(self, coupons: Iterable[SeenCoupon], now: datetime) -> None:
        """Record coupons in any order; a repeated code keeps its latest time and known details."""
        before = dict(self._seen)
        for new in coupons:
            key = (new.store, new.code)
            old = self._seen.get(key, new)
            latest, other = (new, old) if new.posted_at >= old.posted_at else (old, new)
            self._seen[key] = SeenCoupon(
                new.store,
                new.code,
                latest.discount or other.discount,
                latest.url or other.url,
                latest.posted_at,
            )
        self._seen = {k: c for k, c in self._seen.items() if now - c.posted_at <= WINDOW}
        if self._seen != before:
            self._save()

    def _save(self) -> None:
        rows = [{**asdict(c), "posted_at": c.posted_at.isoformat()} for c in self._seen.values()]
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix=f".{self._path.name}.")
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(rows, file, ensure_ascii=False)
        os.replace(tmp, self._path)

    def recent(self, now: datetime) -> list[SeenCoupon]:
        """Return the coupons of the last 24 hours, newest first."""
        recent = [c for c in self._seen.values() if now - c.posted_at <= WINDOW]
        return sorted(recent, key=lambda c: c.posted_at, reverse=True)


def _age(posted_at: datetime, now: datetime) -> str:
    minutes = max(int((now - posted_at).total_seconds()) // 60, 0)
    return f"há {minutes}min" if minutes < 60 else f"há {minutes // 60}h"


def _line(coupon: SeenCoupon, now: datetime) -> str:
    discount = re.sub(r"(?i) off\b", "", coupon.discount).replace(" acima de ", " em ")
    discount = re.sub(r"(\d),00\b", r"\1", discount)
    if coupon.url:
        discount = anchor(coupon.url, discount or "Abrir")
    else:
        discount = escape(discount)
    return f"{_age(coupon.posted_at, now)} <code>{escape(coupon.code)}</code> {discount}".rstrip()


def format_coupon_list(coupons: Sequence[SeenCoupon], now: datetime) -> str:
    """Build the /cupons reply in Telegram HTML, leaving out the oldest when it gets too long.

    Args:
        coupons: Coupons, newest first, as ``CouponHistory.recent`` returns them.
        now: Current aware datetime.
    """
    listed = min(len(coupons), MAX_LISTED)
    while True:
        reply = _format_list(coupons, listed, now)
        if listed <= 1 or utf16_len(unescape(re.sub(r"<[^>]+>", "", reply))) <= MESSAGE_LIMIT:
            return reply
        listed -= 1


def _format_list(coupons: Sequence[SeenCoupon], count: int, now: datetime) -> str:
    """One block per store with the ``count`` newest coupons."""
    if not coupons:
        return "Nenhum cupom nas últimas 24h."
    noun = "cupom" if len(coupons) == 1 else "cupons"
    blocks = [f"🎟 <b>{len(coupons)} {noun}</b> nas últimas 24h"]
    listed = coupons[:count]
    for store in (*_STORES, OTHER_STORES):
        lines = [_line(c, now) for c in listed if c.store == store]
        if lines:
            blocks.append("\n".join([f"<b>{store}</b> ({len(lines)})", *lines]))
    if len(coupons) > len(listed):
        blocks.append(f"… e mais {len(coupons) - len(listed)}, os mais antigos")
    return "\n\n".join(blocks)
