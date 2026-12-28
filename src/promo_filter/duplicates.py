"""Recognise the same coupon or product when another channel posts it in its own words."""

import json
import logging
import os
import re
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from promo_filter.coupon_list import OTHER_STORES, store_name
from promo_filter.coupon_post import is_coupon_post
from promo_filter.matching import normalize

log = logging.getLogger(__name__)

COUPON_WINDOW = timedelta(hours=12)  # stores renew the same coupons daily
PRODUCT_WINDOW = timedelta(hours=24)
SHARED_WORDS = 0.75  # of the shorter title, when the price is the same
SAME_TITLE = 0.8  # of all words of both titles, when the price does not help
MIN_SHARED = 4  # fewer common words are too generic: "blusa feminina canelada"
TITLE_LINES = 3

_NUMBER = r"\d(?:[\d.,]*\d)?"
_AMOUNT = re.compile(rf"(\d+)\s*%|R\$\s*({_NUMBER})")
_PRICE = re.compile(rf"(?i)(\bpor:?\s*)?R\$\s*({_NUMBER})")
# Amounts that are not the price: "de R$ 200", "era R$ 99", "12x de R$ 20", "R$ 30 OFF".
_NOT_PRICE = re.compile(
    rf"(?i)\d+\s*x\s*(?:de\s*)?R\$\s*{_NUMBER}|(?<!partir )\b(?:de|era|antes):?\s*R\$\s*{_NUMBER}"
    rf"|R\$\s*{_NUMBER}\s*(?:off\b|de desconto)"
)
_LINK = re.compile(r"https?://\S+")
_UNIT_GAP = re.compile(r"(?i)\b(\d+)\s+(ml|l|g|kg|gb|tb|cm)\b")
_SIZE = re.compile(r"\d+(?:ml|l|g|kg|gb|tb|cm)")
_COUNT = re.compile(r"\bkit(?: com| de)? (\d+)\b|\b(\d+) ?(?:potes?|unidades?|un|pecas?|x)\b")
_PIECES = re.compile(r"\d+un")  # how _title_words writes a count
_FILLER = frozenset(
    "a as o os e em um uma de da do das dos com sem para por no na nos nas ou kit un".split()
)
# Words of a coupon line that do not tell which coupon it is; the others name its category.
_COUPON_FILLER = _FILLER | frozenset(
    "off desconto acima compra compras minima partir ate limite limitado maximo cupom cupons novo"
    " novos use usem codigo app mercado livre shopee amazon magalu aliexpress selecionados".split()
)


@dataclass(frozen=True)
class Offer:
    """What identifies an alerted post.

    Attributes:
        at: When the post was published (aware datetime).
        store: The store of a coupon post; empty for a product.
        keys: Codes, amounts per line and whole text of a coupon post.
        codes: Coupon codes of a product post.
        words: Words of a product's title.
        price: The product's price, when the post gives one.
        text: The whole normalized text.
    """

    at: datetime
    text: str
    store: str = ""
    keys: tuple[str, ...] = ()
    codes: tuple[str, ...] = ()
    words: tuple[str, ...] = ()
    price: float | None = None


def _value(number: str) -> float:
    """Read '1.299,90', '39.90' and '1.299'."""
    cents = re.search(r"[.,](\d\d)$", number)
    whole = re.sub(r"[.,]", "", number[: cents.start()] if cents else number)
    return float(f"{whole}.{cents[1]}" if cents else whole)


def _coupon_line_key(line: str, codes: Sequence[str]) -> str:
    """Amounts and category of a line: 'R$ 20 OFF em R$ 69' and 'R$20 acima de R$69,00' agree."""
    amounts = {
        f"{m[1]}%" if m[1] else f"R${_value(m[2]):g}" for m in _AMOUNT.finditer(line)
    }
    if not amounts:
        return ""
    rest = set(normalize(_AMOUNT.sub(" ", line)).split())
    rest -= _COUPON_FILLER | {normalize(code) for code in codes}
    return " ".join([*sorted(amounts), *sorted(rest)])


def _title_words(text: str) -> frozenset[str]:
    """Words of the lines up to the price, where slogans and the product's name are."""
    words: set[str] = set()
    lines = [line for line in _LINK.sub("", text).splitlines() if normalize(line)]
    for line in lines[:TITLE_LINES]:
        price = "R$" in line
        name = normalize(_UNIT_GAP.sub(r"\1\2", line.partition("R$")[0]))
        words.update(set(name.split()) - _FILLER)
        words.update(f"{a or b}un" for a, b in _COUNT.findall(name))
        if price:
            break
    return frozenset(words)


def _price(text: str) -> float | None:
    found = list(_PRICE.finditer(_NOT_PRICE.sub("", _LINK.sub("", text))))
    best = next((m for m in found if m[1]), found[0] if found else None)
    return _value(best[2]) if best else None


def _sizes_agree(words: set[str], known: set[str]) -> bool:
    """Tell whether volumes, capacities and piece counts could be of one product."""
    for kind in (_SIZE, _PIECES):
        new, old = ({word for word in title if kind.fullmatch(word)} for title in (words, known))
        if new and old and not (new <= old or old <= new):
            return False
    return True


def _same_product(new: Offer, old: Offer) -> bool:
    """Tell whether both are surely one product and the new post is not cheaper."""
    if new.text == old.text:
        return True
    words, known = set(new.words), set(old.words)
    shared = len(words & known)
    if shared < MIN_SHARED or not _sizes_agree(words, known):
        return False
    same_title = shared / len(words | known) >= SAME_TITLE
    if new.price is None or old.price is None:
        return False
    # Channels round prices by cents; on cheap items a real drop is also small.
    rounding = max(0.01 * old.price, min(1, 0.03 * old.price))
    if abs(new.price - old.price) <= rounding:
        return shared / min(len(words), len(known)) >= SHARED_WORDS
    return same_title and new.price > old.price


class SentAlerts:
    """Alerts of the last hours, kept on disk so that a restart does not repeat them.

    Args:
        path: JSON file with the alerts.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._sent = self._load()

    def _load(self) -> list[Offer]:
        try:
            rows = json.loads(self._path.read_text(encoding="utf-8"))
            return [
                Offer(
                    datetime.fromisoformat(row["at"]),
                    row["text"],
                    row["store"],
                    tuple(row["keys"]),
                    tuple(row["codes"]),
                    tuple(row["words"]),
                    row["price"],
                )
                for row in rows
            ]
        except FileNotFoundError:
            return []
        except (ValueError, KeyError, TypeError):
            log.warning("lista de avisos enviados ilegível; começando vazia")
            return []

    def _save(self) -> None:
        rows = [{**asdict(offer), "at": offer.at.isoformat()} for offer in self._sent]
        try:
            fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix=f".{self._path.name}.")
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(rows, file, ensure_ascii=False)
            os.replace(tmp, self._path)
        except OSError:  # a full disk must not cost an alert
            log.exception("não consegui guardar os avisos enviados")

    def new_offer(self, text: str, codes: Sequence[str], posted_at: datetime) -> Offer | None:
        """Return what to ``add`` once the alert is sent, or None when it repeats a recent one.

        A coupon post repeats when the same store's recent alerts already had all its codes; one
        without codes, when they had all its amounts. A product repeats when title and price
        agree; a lower price or another code is news. In doubt, the post is not a repeat.

        Args:
            text: The post text.
            codes: The coupon codes found in it.
            posted_at: When the post was published (aware datetime).
        """
        whole = normalize(text)
        if is_coupon_post(text):
            title = text.strip().partition("\n")[0]
            store = store_name(title, text)
            if store == OTHER_STORES:
                store = normalize(title)
            by_code = [f"código {code}" for code in codes]
            lines = (_coupon_line_key(line, codes) for line in _LINK.sub("", text).splitlines())
            by_amount = [key for key in lines if key]
            recent = [o for o in self._sent if abs(posted_at - o.at) <= COUPON_WINDOW]
            known = {key for o in recent if o.store == store for key in o.keys}
            if known.issuperset(by_code or by_amount or [whole]):
                return None
            return Offer(posted_at, whole, store=store, keys=(*by_code, *by_amount, whole))
        offer = Offer(
            posted_at,
            whole,
            codes=tuple(codes),
            words=tuple(sorted(_title_words(text))),
            price=_price(text),
        )
        same = [
            old
            for old in self._sent
            if not old.store
            and abs(posted_at - old.at) <= PRODUCT_WINDOW
            and _same_product(offer, old)
        ]
        if same and {code for old in same for code in old.codes}.issuperset(codes):
            return None
        return offer

    def add(self, offer: Offer) -> None:
        """Remember an alert that was sent."""
        self._sent = [o for o in self._sent if offer.at - o.at <= PRODUCT_WINDOW] + [offer]
        self._save()
