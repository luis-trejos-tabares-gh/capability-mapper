"""Finds the capabilities a posting asks for."""
import html
import json
import re
from pathlib import Path

_TAG = re.compile(r"<[^>]+>")


def plain(text: str | None) -> str:
    # Greenhouse escapes its HTML once more, so unescape on both sides of the tag strip.
    return html.unescape(_TAG.sub(" ", html.unescape(text or "")))


def _whole_word(term: str) -> str:
    return rf"(?<![\w+#.]){re.escape(term)}(?![\w+#])"


class Skills:
    def __init__(self, path: Path):
        self.items = json.loads(path.read_text())
        self._patterns = []
        for s in self.items:
            # `aliases` ignore case; `exact` is for names that are also everyday words.
            parts = [f"(?i:{_whole_word(a)})" for a in s.get("aliases", [])]
            parts += [_whole_word(e) for e in s.get("exact", [])]
            self._patterns.append((s["id"], re.compile("|".join(parts))))

    def find(self, text: str) -> list[str]:
        return [sid for sid, pattern in self._patterns if pattern.search(text)]
