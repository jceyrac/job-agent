"""Deterministic, sanitized HTML → Markdown (spec 050, cto K5).

Converts the bounded subset of third-party job-description HTML the scrapers see
into Markdown the front already renders (`react-markdown`, without `rehype-raw`).
Sanitization (Principle VII): `script`/`style`/`iframe`/form and `head` are
dropped; links keep only `http(s)`/`mailto`; no raw HTML is passed through.

Uses `beautifulsoup4` (already a scraper dependency) — no new dependency.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup, NavigableString, Tag

_DROP_TAGS = {"script", "style", "iframe", "form", "head", "noscript", "object", "embed"}
# Containers recurse (their nested blocks each become their own line); leaf
# blocks render inline. Keeping `<div>`/`<section>` out of the leaf set is what
# stops `<div><p><strong>Title</strong></p><p>body…</p></div>` from being glued
# into `**Title** body…` — the splitter can then see a standalone `**Title**`.
_CONTAINER_TAGS = {"html", "body", "div", "section", "article", "header", "footer", "main", "aside"}
_LEAF_BLOCK_TAGS = {"p", "li", "blockquote", "pre"}
_HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}

_ALLOWED_LINK_SCHEMES = ("http", "https", "mailto")


def _clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _link_href(href: str | None) -> str | None:
    if not href:
        return None
    href = href.strip()
    scheme = urlparse(href).scheme.lower()
    return href if scheme in _ALLOWED_LINK_SCHEMES else None


def _render_inline(el) -> str:
    """Render one node (string or tag) to inline Markdown, sanitized."""
    if isinstance(el, NavigableString):
        return str(el)
    if not isinstance(el, Tag):
        return ""
    name = el.name or ""
    if name in _DROP_TAGS:
        return ""
    inner = "".join(_render_inline(c) for c in el.children)
    if name in ("strong", "b"):
        return f"**{inner}**"
    if name in ("em", "i"):
        return f"*{inner}*"
    if name == "code":
        return f"`{inner}`"
    if name == "a":
        href = _link_href(el.get("href"))
        return f"[{inner}]({href})" if href else inner
    if name == "br":
        return "\n"
    return inner


def html_to_markdown(html: str) -> str:
    """Convert `html` to sanitized Markdown (headings/lists/paragraphs/links/emphasis)."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(_DROP_TAGS):
        tag.decompose()

    lines: list[str] = []

    def _walk(el):
        for child in el.children:
            if isinstance(child, NavigableString):
                text = _clean_text(str(child))
                if text:
                    lines.append(text)
                continue
            if not isinstance(child, Tag):
                continue
            name = child.name or ""
            if name in _DROP_TAGS:
                continue
            if name in _CONTAINER_TAGS:
                _walk(child)  # recurse — nested blocks each become their own line
                continue
            if name in _HEADING_TAGS:
                level = int(name[1])
                text = _clean_text(_render_inline(child))
                if text:
                    lines.append(f"{'#' * level} {text}")
            elif name in ("ul", "ol"):
                for li in child.find_all("li", recursive=False):
                    text = _clean_text(_render_inline(li))
                    if text:
                        bullet = "-" if name == "ul" else "1."
                        lines.append(f"{bullet} {text}")
            elif name in _LEAF_BLOCK_TAGS:
                text = _clean_text(_render_inline(child))
                if text:
                    lines.append(text)
            else:
                # Inline tag at the top level (a/strong/em/…) — render it.
                text = _clean_text(_render_inline(child))
                if text:
                    lines.append(text)

    _walk(soup)

    out: list[str] = []
    for line in lines:
        if not line:
            if out and out[-1] != "":
                out.append("")
        else:
            out.append(line)
    return "\n".join(out).strip()
