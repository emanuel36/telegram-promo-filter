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
    r"(?i)[\s,–-]*(?:com\s+)?limit(?:e|ado)\s*(?:de\s+|a\s+|em\s+)?(R\$\s*[\d.,]*\d)(?:\s*OFF)?"
)
_UP_TO = re.compile(r"(?i)(?<!\bcom)(?<!\bde)[\s·,–-]+até (R\$[\d.,]*\d)(?: de desconto)?")
_LEADING_SYMBOLS = re.compile(r"^[^\w(+\[⚠]+")
_BOILERPLATE = re.compile(
    r"(?i)mostrar mais|^verifique se o cupom est|^confira nossos outros grupos|^\(an[uú]ncio\)$"
    r"|^ative as notifica[cç][oõ]es"
)
# Links that only advertise the channel's own groups.
_OWN_LINK = re.compile(r"(?i)^(?:(?:link para )?entr(?:e|ar) no grupo|visto em)\b\W*https?://\S+$")
# Labels that say nothing beyond "redeem" or "cart"; any other label is kept as written.
_REDEEM = re.compile(
    r"(?i)(?:resgat\w*|ative|teste)(?: (?:os?|seus?) cupo[mn]s?)?(?: por)?(?: aqui)?"
    r"(?: (?:pra|para) ajudar o grupo)?|link|pegar cupo[mn]s?|(?:ver|acessar) oferta"
)
_CART = re.compile(r"(?i)(?:link do )?carrinho")
# "SSD R$ 299 com cupom X" sells a product; "ÚLTIMOS MINUTOS! Cupom Shopee" announces coupons.
_PRODUCT_LEAD = re.compile(r"(?i)R\$\s*\d|\b(?:com|use|usando|no|o)\s*$")
_PRICE_LINE = re.compile(r"(?i)por:?\s*R\$\s*\d(?!.*(?:%|\boff\b|compra|cashback))")
# A price anywhere, as in "R$ 159 no PIX" or "de R$ 200 por R$ 159", but not "R$ 20 OFF".
_PRODUCT_PRICE = re.compile(
    r"(?i)(?:^|\bpor:?\s*)R\$\s*\d(?![\d.,]*\s*(?:off\b|de desconto|em cupo))"
)
# Lines that announce coupons when the first line does not: "CUPONS", "Pegar cupom: <link>".
_COUPONS_HEADER = re.compile(r"(?i)cupons\W*")
_STORE_COUPON = re.compile(
    r"(?i:cupom na (?!p[aá]gina|loja|tela|compra|descri|promo[cç]|sacola|bio\b|live\b))"
    r"([A-Z][\w ]+)"
)
_GET_COUPON = re.compile(r"(?i)pegar cupo[mn]s?\s*:")
_NEW_COUPONS = re.compile(
    r"(?i)^(?:(?:cheg(?:ou|aram)\s+)?novos?\s+)?cupo[mn]s?\b(?:\s+d[aeo]s?\b)?\W*"
)
_USE_COUPON = re.compile(r"(?i)(?:(?:usem?|utilizem?)\s*)?(?:o\s*)?(?:cupo[mn]|c[oó]digo)?")
_TITLE_DISCOUNT = re.compile(
    r"(?i)^(.*?\bcupo[mn]s?\b.*?)\s+(?:com\s+)?(?:de\s+)?"
    r"((?:at[eé]\s+)?(?:\d+\s*%|R\$\s*[\d.,]*\d\s*(?:off\b|de desconto)).*)$"
)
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
    links: list[tuple[str, str]] = field(default_factory=list)  # redeem and cart buttons
    details: list[tuple[str, str]] = field(default_factory=list)  # text and link, in post order


def _lines(text: str) -> list[str]:
    """Lines with text, without leading symbols, invisible characters and boilerplate."""
    text = text.replace("\u20e3", ".").replace("\u200b", "").replace("\ufe0f", "")
    lines = (" ".join(_LEADING_SYMBOLS.sub("", line).split()) for line in text.splitlines())
    return [
        line
        for line in lines
        if line
        and not _OWN_LINK.search(line)
        and (_URL.search(line) or not _BOILERPLATE.search(line))
    ]


def _tidy_amounts(line: str) -> str:
    """'15% OFF em R$ 159, Limite de R$ 40 OFF' -> '15% OFF em R$159, até R$40'."""
    tidy = _CAP.sub(r", até \1", line)
    tidy = re.sub(r"R\$\s+", "R$", tidy)
    tidy = _UP_TO.sub(r", até \1", tidy)
    return re.sub(r"(?i)\s*·\s*acima", " acima", tidy)


def _shorten(discount: str) -> str:
    """Tidy a discount and drop what surrounds it, such as '- Cupom:' before the code."""
    short = re.sub(r"(?i)[\s\-–·]+cupom\s*:?\s*$", "", _tidy_amounts(discount))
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


def _has_loose_discount(post: _Post) -> bool:
    """Tell whether a line with a discount was left without a code."""
    return any(_DISCOUNT.search(line) for line, url in post.details if not url)


def _repeats_store(line: str, title: str) -> bool:
    """Tell whether the line is a bare 'Cupom na <store>' for a store the title already names."""
    store = _STORE_COUPON.fullmatch(line)
    return store is not None and store[1].lower() in title.lower()


def _parse(text: str, codes: Sequence[str]) -> _Post:
    """Split a post into coupons, links and notes; a line it cannot place becomes a note."""
    title, *lines = _lines(text)
    post = _Post(title)
    lines = [line for line in lines if not _repeats_store(line, title)]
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
            elif _REDEEM.fullmatch(name) or _CART.fullmatch(name):
                post.links.append((name, address))
            else:
                post.details.append((name, address))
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
        elif _COUPONS_HEADER.fullmatch(line):
            section = category = ""
        elif codes and _DISCOUNT.search(line):
            if discount:
                post.details.append((discount, ""))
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
            and not _COUPONS_HEADER.fullmatch(next_line)
        ):
            section = line.capitalize()
        else:
            post.details.append((line, ""))
    if discount:
        post.details.insert(0, (discount, ""))
    if len(post.coupons) == 1 and not _DISCOUNT.search(post.coupons[0].discount):
        only = post.coupons[0]
        if _USE_COUPON.fullmatch(only.discount):
            only.discount = ""
        in_title = _TITLE_DISCOUNT.match(title)
        if in_title and not _has_loose_discount(post):
            post.title = in_title[1]
            only.discount = " · ".join(p for p in (_shorten(in_title[2]), only.discount) if p)
    return post


def anchor(url: str, text: str) -> str:
    """Build a Telegram HTML link."""
    return f'<a href="{escape(url)}">{escape(text)}</a>'


def _coupon_line(coupon: Coupon) -> str:
    where = escape(coupon.category)
    if coupon.url:
        where = anchor(coupon.url, coupon.category or "Lista")
    discount = escape(re.sub(r"(?i) off\b", "", coupon.discount))
    return " · ".join(p for p in (f"<code>{escape(coupon.code)}</code>", discount, where) if p)


def is_coupon_post(text: str) -> bool:
    """Return True when the post announces coupons, not a product.

    Either its first line says so, or a later line is a coupon header or coupon link, and no line
    gives a product price.
    """
    lines = _lines(text)
    if not lines or any(_PRICE_LINE.match(line) for line in lines):
        return False
    word = _COUPON_WORD.search(lines[0])
    if word:
        return not _PRODUCT_LEAD.search(lines[0][: word.start()])
    if any(_PRODUCT_PRICE.search(line) for line in lines) or re.search(
        r"(?i)R\$\s*\d(?![\d.,]*\s*off\b)", lines[0]
    ):
        return False
    return any(
        _COUPONS_HEADER.fullmatch(line) or _STORE_COUPON.fullmatch(line) or _GET_COUPON.match(line)
        for line in lines[1:]
    )


def _is_clear(post: _Post, text: str, codes: Sequence[str]) -> bool:
    """Tell whether every code got its own discount and every link has a place in the alert.

    A single code may lack a discount when the post shows none it could belong to.
    """
    placed = sorted(coupon.code for coupon in post.coupons)
    links = len(post.links) + sum(1 for _, url in post.details if url)
    links += len({coupon.url for coupon in post.coupons if coupon.url})
    return (
        placed == sorted(codes)
        and (
            all(_DISCOUNT.search(c.discount) for c in post.coupons)
            or (len(codes) == 1 and not _has_loose_discount(post))
        )
        and links >= len({_clean_url(url) for url in _URL.findall("\n".join(_lines(text)))})
    )


def read_coupon_post(text: str, codes: Sequence[str]) -> tuple[str, list[Coupon]]:
    """Return the title and the coupons of a post for which ``is_coupon_post`` holds.

    A coupon without its own product list gets the post's redeem or list link. When the layout is
    unclear, the codes come without discount or link instead of possibly wrong ones.
    """
    post = _parse(text, codes)
    title = _lines(text)[0]  # whole, so the store can be read from it
    if not _is_clear(post, text, codes):
        return title, [Coupon(code, "", "") for code in codes]
    useful = [url for name, url in post.links if _REDEEM.fullmatch(name)]
    useful += [url for name, url in post.details if url and name.lower().startswith("lista")]
    shared = useful[0] if useful else ""
    for coupon in post.coupons:
        coupon.url = coupon.url or shared
    return title, post.coupons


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
    title = _COUPON_WORD.sub("", _NEW_COUPONS.sub("", post.title)).replace("!", "")
    title = " ".join(title.split()).strip(" -:")
    title = title[:1].upper() + title[1:]
    details = [
        f"{escape(_shorten(name))}: {anchor(url, 'abrir')}" if url else escape(_tidy_amounts(name))
        for name, url in post.details
    ]
    footer = [
        anchor(url, "Carrinho" if _CART.fullmatch(name) else "Resgatar")
        for name, url in post.links
    ]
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
