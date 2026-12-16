"""core/text_repair.py — repair characters lost upstream (pure, no I/O).

Some Indeed employer feeds reach the API with typographic apostrophes and the oe ligature already replaced
by "?" (measured: "l?assurance", "c?ur"; present in the HTML Indeed returns, before any code of ours runs).
Only the unambiguous cases are repaired: an elision letter or an English contraction stem, then "?", then
what must follow it; and the oe words. Real question marks, URLs and anything already typeset are untouched.
"""
from __future__ import annotations

import re

_APOS = "’"
_OE_CHAR = "œ"
_V = "aeiouyàâäéèêëîïôöùûühAEIOUYÀÂÉÈÊÎÔÙÛH"
# Not part of a URL or a longer token: not preceded by a letter, digit or one of / = & . : - _
_START = r"(?<![\w/=&.:\-])"

_FR = re.compile(rf"{_START}(qu|jusqu|lorsqu|puisqu|presqu|[ldjmtsncLDJMTSNC])\?(?=[{_V}])")
_FR_AUJ = re.compile(rf"{_START}(aujourd)\?(?=hui)", re.I)
_EN = re.compile(r"(?<=n)\?(?=t\b)|(?<=[A-Za-z])\?(?=(?:ll|ve|re)\b)")
_OE = re.compile(r"\b([CcSsWw]|[Mm]ain)\?(ur|urs)\b|(?<!\w)\?(uvre|uvres|il)\b|\b([Vv])\?(u|ux)\b")


def repair_lost_marks(text: str) -> str:
    if not text or "?" not in text:
        return text
    text = _OE.sub(lambda m: m.group(0).replace("?", _OE_CHAR), text)   # first: "c?ur" is not "c?" + "ur"
    text = _FR.sub(lambda m: m.group(1) + _APOS, text)
    text = _FR_AUJ.sub(lambda m: m.group(1) + _APOS, text)
    text = _EN.sub(_APOS, text)
    return text
