"""Keyword rules and text matching, insensitive to case and accents."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

_NON_WORD = re.compile(r"[\W_]+")


def normalize(text: str) -> str:
    """Lowercase, strip accents, turn punctuation into spaces and collapse them."""
    decomposed = unicodedata.normalize("NFKD", text)
    no_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return _NON_WORD.sub(" ", no_accents.casefold()).strip()


@dataclass(frozen=True)
class Rule:
    """One line of the keyword list.

    Attributes:
        raw: The line as the user wrote it.
        term: Normalized phrase that must appear.
        excludes: Normalized phrases that cancel the match.
    """

    raw: str
    term: str
    excludes: tuple[str, ...]


def parse_rule(line: str) -> Rule | None:
    """Parse ``termo -exclusão ...``; return None for blanks, comments and exclusion-only lines."""
    raw = line.strip()
    if not raw or raw.startswith("#"):
        return None
    tokens = raw.split()
    term = normalize(" ".join(t for t in tokens if not t.startswith("-")))
    excludes = tuple(e for t in tokens if t.startswith("-") and (e := normalize(t[1:])))
    if not term:
        return None
    return Rule(raw=raw, term=term, excludes=excludes)


def parse_rules(lines: Iterable[str]) -> list[Rule]:
    """Parse every valid line, skipping the rest."""
    return [rule for line in lines if (rule := parse_rule(line))]


def _contains(norm_text: str, phrase: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(phrase), norm_text) is not None


def find_match(rules: list[Rule], text: str) -> Rule | None:
    """Return the first rule whose term appears in ``text`` and none of its exclusions do."""
    norm = normalize(text)
    if not norm:
        return None
    for rule in rules:
        if _contains(norm, rule.term) and not any(_contains(norm, e) for e in rule.excludes):
            return rule
    return None
