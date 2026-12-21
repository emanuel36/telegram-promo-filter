"""Keyword list stored in a text file, editable by hand or by bot commands."""

import os
import tempfile
from pathlib import Path

from promo_filter.matching import Rule, normalize, parse_rule, parse_rules


class KeywordStore:
    """Keyword file with reload on change.

    Args:
        path: The keyword file; created empty when missing.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.touch(exist_ok=True)
        self._mtime_ns: int | None = None
        self._rules: list[Rule] = []

    def _lines(self) -> list[str]:
        self._path.touch(exist_ok=True)
        return self._path.read_text(encoding="utf-8").splitlines()

    def _write(self, lines: list[str]) -> None:
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix=".keywords-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("".join(f"{line}\n" for line in lines))
        os.replace(tmp, self._path)

    def rules(self) -> list[Rule]:
        """Return the parsed rules, reading the file again when it changed."""
        self._path.touch(exist_ok=True)
        mtime_ns = self._path.stat().st_mtime_ns
        if mtime_ns != self._mtime_ns:
            self._rules = parse_rules(self._lines())
            self._mtime_ns = mtime_ns
        return self._rules

    def entries(self) -> list[str]:
        """Return the valid lines as written."""
        return [rule.raw for rule in parse_rules(self._lines())]

    def add(self, line: str) -> bool:
        """Append ``line``; return False when it is invalid or already listed."""
        rule = parse_rule(line)
        if rule is None:
            return False
        if any(normalize(raw) == normalize(rule.raw) for raw in self.entries()):
            return False
        self._write([*self._lines(), rule.raw])
        return True

    def remove(self, line: str) -> bool:
        """Remove the entry equal to ``line`` ignoring case and accents; keep everything else."""
        target = normalize(line)
        lines = self._lines()
        kept = [ln for ln in lines if not (parse_rule(ln) and normalize(ln) == target)]
        if len(kept) == len(lines):
            return False
        self._write(kept)
        return True
