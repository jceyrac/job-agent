"""stem.py — light in-house stemmer + tokenizer (spec 036b, US4c/US9).

Shared by ``lint.py`` (``unsupported_terms``) and ``select.py`` (selection scoring).
The root is not linguistically exact; it only needs to be *consistent* across
target / CV / master so related word forms share one stem (tokenized/tokenization,
stake/staking, service/services). Public functions so no module imports a private
cross-module name.
"""

import re

_WORD_RE = re.compile(r"[a-z0-9]+")
_STEM_SUFFIXES = (
    "ization", "isation", "ized", "ised", "ize", "ise", "ing", "ed", "es", "s", "e",
)


def stem(word: str) -> str:
    """Repeatedly strip a known suffix so word forms share one root."""
    w = word.lower()
    while len(w) >= 3:
        stripped = False
        for suf in _STEM_SUFFIXES:
            if w.endswith(suf) and len(w) - len(suf) >= 3:
                w = w[: -len(suf)]
                stripped = True
                break
        if not stripped:
            break
    return w


def tokenize(text: str) -> list[str]:
    """Lowercase + split on non-alphanumeric (no parser dependency)."""
    return _WORD_RE.findall(str(text).lower())
