"""Presentation search contract: literal text, or ordered fragments with Excel '*'."""

from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class TextSearch:
    parts: tuple[str, ...]
    wildcard: bool
    exact: bool = False

    @property
    def unrestricted(self) -> bool:
        return not any(self.parts)

    def matches(self, value: str | None) -> bool:
        if self.unrestricted:
            return True
        text = (value or "").upper()
        if not self.wildcard:
            return text == self.parts[0] if self.exact else self.parts[0] in text
        position = 0
        last = len(self.parts) - 1
        for index, part in enumerate(self.parts):
            if not part:
                continue
            if index == 0:
                if not text.startswith(part):
                    return False
                found = 0
            elif index == last:
                found = len(text) - len(part)
                if found < position or not text.endswith(part):
                    return False
            else:
                found = text.find(part, position)
                if found < 0:
                    return False
            position = found + len(part)
        return True

    def sql_like(self) -> str:
        """Bound LIKE value with '/' escape; SQL metacharacters remain literal."""
        escaped = [
            part.replace("/", "//").replace("%", "/%").replace("_", "/_") for part in self.parts
        ]
        pattern = "%".join(escaped)
        return pattern if self.wildcard or self.exact else "%" + pattern + "%"

    def matches_fields(self, values: Iterable[str | None], *, joined: bool = False) -> bool:
        fields = tuple(value or "" for value in values)
        if joined and not self.wildcard:
            return self.matches(" ".join(fields))
        return any(self.matches(value) for value in fields)


@lru_cache(maxsize=512)
def text_search(query: str, *, exact: bool = False) -> TextSearch:
    """Plain queries retain contains/exact behavior; '*' alone matches everything.

    A wildcard consumes zero or more characters. Fragments without a leading or
    trailing '*' are anchored. '~*' and '~~' search a literal asterisk or tilde.
    Matching uses ordered substring scans, without user-controlled regexes.
    """
    value = query.strip().upper()
    parts = [""]
    wildcard = False
    index = 0
    while index < len(value):
        char = value[index]
        if char == "~" and index + 1 < len(value) and value[index + 1] in "*~":
            index += 1
            parts[-1] += value[index]
        elif char == "*":
            wildcard = True
            if parts[-1] or len(parts) == 1:
                parts.append("")
        else:
            parts[-1] += char
        index += 1
    return TextSearch(tuple(parts), wildcard, exact)
