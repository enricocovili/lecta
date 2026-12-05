"""Small text helpers: slugs, LaTeX → plain text, headings, search terms."""

from __future__ import annotations

import re
import unicodedata

from . import latexmacros

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(value: str, max_len: int = 60) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    value = _SLUG_RE.sub("-", value.lower()).strip("-")
    return (value[:max_len].rstrip("-")) or "untitled"


_COMMENT_RE = re.compile(r"(?<!\\)%.*")
# Drawings and tables go; a figure keeps its caption and the text beside its picture.
_ENV_DROP_RE = re.compile(r"\\begin\{(tikzpicture|table|circuitikz|forest|tikzcd)\}.*?\\end\{\1\}", re.S)
_HEADING_RE = re.compile(r"\\(chapter|section|subsection|subsubsection|paragraph)\*?\s*(\[[^\]]*\])?\s*\{([^{}]*)\}")
_CMD_WITH_ARG_KEEP = re.compile(r"\\(textbf|textit|emph|underline|texttt|textsc|mathrm|mathbf|text|review|todo)\s*(?:\[[^\]]*\])?\s*\{([^{}]*)\}")
_CMD_RE = re.compile(r"\\[a-zA-Z@]+\*?(\[[^\]]*\])?")
_BRACES_RE = re.compile(r"[{}]")
_WS_RE = re.compile(r"[ \t]+")


def latex_to_text(src: str) -> str:
    """Rough LaTeX markup stripping, good enough for search."""
    s = latexmacros.without_images(_COMMENT_RE.sub("", src))
    s = _ENV_DROP_RE.sub(" ", s)
    s = _HEADING_RE.sub(lambda m: "\n" + m.group(3) + "\n", s)
    for _ in range(3):
        s = _CMD_WITH_ARG_KEEP.sub(r"\2", s)
    s = re.sub(r"\\begin\{minipage\}(\[[^\]]*\])*\{[^}]*\}", " ", s)
    s = re.sub(r"\\(begin|end)\{[^}]*\}(\[[^\]]*\])?", " ", s)
    s = re.sub(r"\\(label|ref|eqref|cite|includegraphics|input)\*?(\[[^\]]*\])?\{[^}]*\}", " ", s)
    s = _CMD_RE.sub(" ", s)
    s = _BRACES_RE.sub("", s)
    s = s.replace("~", " ").replace("$", " ")
    s = _WS_RE.sub(" ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    return s.strip()


def headings(src: str) -> list[tuple[str, str]]:
    """[(level, title)] for chapter/section/subsection headings."""
    return [(m.group(1), m.group(3).strip()) for m in _HEADING_RE.finditer(_COMMENT_RE.sub("", src))]


def keywords_simple(q: str) -> list[str]:
    """Search terms of a query (quotes and operators stripped)."""
    return [t for t in re.findall(r"[\w\\]+", q) if len(t) > 1 and t.lower() not in ("or", "and", "not")]
