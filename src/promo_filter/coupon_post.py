"""Short alert for posts that only announce coupons, one line per code."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from html import escape, unescape

from promo_filter.alerts import MESSAGE_LIMIT, utf16_len

_COUPON_WORD = re.compile(r"(?i)\bcupo[mn]s?\b")
_URL = re.compile(r"https?://\S+")
_DISCOUNT = re.compile(r"(?i)\d\s*%|R\$\s*\d|cashback")
_CAP = re.compile(
    r"(?i),?\s*(?:com\s+)?limit(?:e|ado)\s*(?:de\s+|a\s+|em\s+)?(R\$\s*[\d.,]*\d)(?:\s*OFF)?"
)
_LEADING_SYMBOLS = re.compile(r"^[^\w(+\[⚠]+")
_BOILERPLATE = re.compile(
    r"(?i)mostrar mais|^verifique se o cupom est|^confira nossos outros grupos|^\(an[uú]ncio\)$"
)
# Labels that say nothing beyond "redeem" or "cart"; any other label is kept as written.
_REDEEM = re.compile(
    r"(?i)(?:resgat\w*|ative|teste)(?: (?:os?|seus?) cupo[mn]s?)?(?: por)?(?: aqui)?"
    r"(?: (?:pra|para) ajudar o grupo)?|link"
)
_CART = re.compile(r"(?i)(?:link do )?carrinho")
# "SSD R$ 299 com cupom X" sells a product; "ÚLTIMOS MINUTOS! Cupom Shopee" announces coupons.
_PRODUCT_LEAD = re.compile(r"(?i)R\$\s*\d|\b(?:com|use|usando|no|o)\s*$")


@dataclass
class Coupon:
    """One code of a coupon post, with the link to its products or to the redeem page."""

    code: str
    discount: str
    category: str
    url: str = ""


@dataclass
class _Post:
    title: str
    coupons: list[Coupon] = field(default_factory=list)
    links: list[tuple[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _lines(text: str) -> list[str]:
    """Lines with text, without leading symbols, invisible characters and boilerplate."""
    text = text.replace("\u20e3", ".").replace("\u200b", "").replace("\ufe0f", "")
    lines = (" ".join(_LEADING_SYMBOLS.sub("", line).split()) for line in text.splitlines())
    return [
        line for line in lines if line and (_URL.search(line) or not _BOILERPLATE.search(line))
    ]


def _shorten(discount: str) -> str:
    """'15% OFF em R$ 159, Limite de R$ 40 OFF: 🎟' -> '15% OFF em R$159, até R$40'."""
    short = _CAP.sub(r", até \1", discount)
    short = re.sub(r"R\$\s+", "R$", short)
    short = re.sub(r"(?i)[\s·,]+até (R\$[\d.,]*\d)(?: de desconto)?", r", até \1", short)
    short = re.sub(r"(?i)\s*·\s*acima", " acima", short)
    short = re.sub(r"(?i)[\s\-–·]+cupom\s*:?\s*$", "", short)
    return " ".join(re.sub("[🎟🏷]", "", short).split()).strip(" :-–,")


def _has_code(line: str, code: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(code)}(?![\w-])", line) is not None


def _link_label(line: str) -> str:
    return _URL.sub("", line).strip(" :")


def _clean_url(url: str) -> str:
    """Drop the punctuation that follows a link in a sentence, as Telegram does."""
    return url.rstrip(").,;!")


def _is_bare_url(line: str) -> bool:
    return _URL.search(line) is not None and not _link_label(line)


def _attach_list(coupons: list[Coupon], url: str) -> bool:
    """Give a product list to the last coupons that share a category and have none yet."""
    if not coupons or coupons[-1].url:
        return False
    category = coupons[-1].category
    for coupon in reversed(coupons):
        if coupon.url or coupon.category != category:
            break
        coupon.url = url
    return True


def _parse(text: str, codes: Sequence[str]) -> _Post:
    """Split a post into coupons, links and notes; a line it cannot place becomes a note."""
    title, *lines = _lines(text)
    post = _Post(title)
    section = category = discount = label = ""
    for i, line in enumerate(lines):
        next_line, line_after = [*lines[i + 1 : i + 3], "", ""][:2]
        found = [code for code in codes if _has_code(line, code)]
        url = _URL.search(line)
        if url:
            name = _link_label(line) or label or "Link"
            label = ""
            address = _clean_url(url.group())
            if name.lower().startswith("lista") and _attach_list(post.coupons, address):
                category = ""
            else:
                post.links.append((name, address))
        elif found:
            own = line
            for code in found:
                own = own.replace(code, "")
            own = _shorten(own)
            known = {coupon.code: coupon.discount for coupon in post.coupons}
            if not discount and all(
                code in known and (own == known[code] or not _COUPON_WORD.sub("", own))
                for code in found
            ):
                continue  # the post repeats a coupon already listed
            if discount and not _DISCOUNT.search(own):  # "Cupom: CODE", discount on a line above
                own, discount = discount, ""
            post.coupons += [Coupon(code, own, category) for code in found]
        elif _is_bare_url(next_line):
            label = line.strip(" :")
        elif _DISCOUNT.search(line):
            if discount:
                post.notes.append(discount)
            discount = _shorten(line)
        elif any(_has_code(next_line, code) for code in codes) or (
            _DISCOUNT.search(next_line) and any(_has_code(line_after, code) for code in codes)
        ):
            category = f"{section}, {line}" if section else line
            section = ""
        elif (
            any(_has_code(line_after, code) for code in codes)
            and not _URL.search(next_line)
            and not line.startswith("⚠")
        ):
            section = line.capitalize()
        else:
            post.notes.append(line)
    if discount:
        post.notes.insert(0, discount)
    return post


def anchor(url: str, text: str) -> str:
    """Build a Telegram HTML link."""
    return f'<a href="{escape(url)}">{escape(text)}</a>'


def _coupon_line(coupon: Coupon) -> str:
    where = escape(coupon.category)
    if coupon.url:
        where = anchor(coupon.url, coupon.category or "Lista")
    discount = escape(coupon.discount.replace(" OFF", ""))
    return " · ".join(p for p in (f"<code>{escape(coupon.code)}</code>", discount, where) if p)


def is_coupon_post(text: str) -> bool:
    """Return True when the post announces coupons, not a product: its first line says so."""
    lines = _lines(text)
    word = _COUPON_WORD.search(lines[0]) if lines else None
    return word is not None and not _PRODUCT_LEAD.search(lines[0][: word.start()])


def _is_clear(post: _Post, text: str, codes: Sequence[str]) -> bool:
    """Tell whether every code got its own discount and every link has a place in the alert."""
    placed = sorted(coupon.code for coupon in post.coupons)
    links = len(post.links) + len({coupon.url for coupon in post.coupons if coupon.url})
    return (
        placed == sorted(codes)
        and all(_DISCOUNT.search(coupon.discount) for coupon in post.coupons)
        and links >= len({_clean_url(url) for url in _URL.findall(text)})
    )


def read_coupon_post(text: str, codes: Sequence[str]) -> tuple[str, list[Coupon]]:
    """Return the title and the coupons of a post for which ``is_coupon_post`` holds.

    A coupon without its own product list gets the post's redeem or list link. When the layout is
    unclear, the codes come without discount or link instead of possibly wrong ones.
    """
    post = _parse(text, codes)
    if not _is_clear(post, text, codes):
        return post.title, [Coupon(code, "", "") for code in codes]
    useful = [
        url for name, url in post.links if _REDEEM.fullmatch(name) or name.lower()[:5] == "lista"
    ]
    shared = useful[0] if useful else ""
    for coupon in post.coupons:
        coupon.url = coupon.url or shared
    return post.title, post.coupons


def format_coupon_alert(text: str, codes: Sequence[str], link: str) -> str | None:
    """Format a coupon post as a short Telegram HTML alert.

    Args:
        text: The post text; ``is_coupon_post`` must hold for it.
        codes: The coupon codes found in the text.
        link: Link to the post.

    Returns:
        Title, one line per coupon, the remaining details and short links; or None when the
        post is laid out in a way that could pair a code with the wrong discount or lose a link.
    """
    post = _parse(text, codes)
    if not _is_clear(post, text, codes):
        return None
    title = " ".join(_COUPON_WORD.sub("", post.title).replace("!", "").split()).strip(" -:")
    details = [escape(note) for note in post.notes]
    footer = []
    for name, url in post.links:
        if _CART.fullmatch(name):
            footer.append(anchor(url, "Carrinho"))
        elif _REDEEM.fullmatch(name):
            footer.append(anchor(url, "Resgatar"))
        else:
            details.append(f"{escape(_shorten(name))}: {anchor(url, 'abrir')}")
    footer.append(anchor(link, "Post"))
    blocks = [
        f"🎟 <b>{escape(title or 'Cupom')}</b>",
        "\n".join(_coupon_line(coupon) for coupon in post.coupons),
        "\n".join(details),
        " · ".join(footer),
    ]
    alert = "\n\n".join(block for block in blocks if block)
    visible = unescape(re.sub(r"<[^>]+>", "", alert))
    return alert if utf16_len(visible) <= MESSAGE_LIMIT else None
