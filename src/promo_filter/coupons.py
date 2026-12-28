"""Find discount codes in a post, so the alert can show them ready to copy."""

import re
from collections.abc import Iterable

_KEYWORD = re.compile(r"(?i)\b(?:cupo[mn]s?|c[oó]digos?)\b")
_TOKEN_SPLIT = re.compile(r"[\s:;,.!?()\[\]{}\"'“”–—]+")
_CODE = re.compile(r"[A-Z0-9][A-Z0-9_-]{3,24}")
_SPAN_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{3,29}")
_STORES = frozenset("SHOPEE AMAZON MAGALU KABUM ALIEXPRESS TEMU SHEIN".split())
_WORDS_AFTER_KEYWORD = 4
# "CUPOM PAGUE MENOS" names a store; "CUPOM PROMO10" or "CUPOM VOLTA FICA R$ 20" gives a code.
_CAPITAL_PHRASE = re.compile(
    r"[ \t(]+[A-Z]{4,}[ \t]+"
    r"(?!(?:FICA|VALE|PARA|HOJE|AQUI|AGORA|ATIVO|LIBERADO|RENOVADO|ESGOTA\w*)\b)[A-Z]{4,}\b"
)
_DISCOUNT = re.compile(r"(?i)%|\boff\b|cashback")


def _after_keywords(text: str) -> Iterable[str]:
    """Yield the first code-looking token after each coupon keyword.

    The token right after the keyword counts as is; a token a few words later counts only when
    it has a digit, which keeps capitalised words such as store names out.
    """
    for match in _KEYWORD.finditer(text):
        rest = text[match.end() : match.end() + 80]
        names_something = _CAPITAL_PHRASE.match(rest) is not None
        tokens = [t for t in _TOKEN_SPLIT.split(rest) if t][:_WORDS_AFTER_KEYWORD]
        for i, token in enumerate(tokens):
            if _KEYWORD.fullmatch(token):
                break  # the next match starts from it
            if token in _STORES:
                continue
            first = i == 0 and not names_something
            if _CODE.fullmatch(token) and (first or any(c.isdigit() for c in token)):
                yield token
                break


def _ending_discount_lines(text: str) -> Iterable[str]:
    """Yield codes that close a discount line, as in '20% OFF em R$ 99: CODE'."""
    for line in text.splitlines():
        discount, _, end = line.rpartition(":")
        code = end.strip(" \t\u200b\ufe0f🎟🏷")
        if (
            _CODE.fullmatch(code)
            and any(c.isalpha() for c in code)
            and _DISCOUNT.search(discount)
        ):
            yield code


def find_coupons(text: str, monospace_spans: Iterable[str] = ()) -> list[str]:
    """Return the post's coupon codes, without repeats, from the surest clue on.

    Args:
        text: The post text.
        monospace_spans: Texts the channel formatted as code, which channels use for coupons;
            these come first.

    Returns:
        The codes found, at most once each.
    """
    spans = (s.strip() for s in monospace_spans)
    found = [s for s in spans if _SPAN_CODE.fullmatch(s)]
    found += _after_keywords(text)
    found += _ending_discount_lines(text)
    return list(dict.fromkeys(found))
