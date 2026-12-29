"""Turns copied HTML into (text, styles) pieces for a simple formatted preview."""
import re
from html.parser import HTMLParser

BLOCKS = {"p", "div", "li", "ul", "ol", "tr", "table", "blockquote", "pre",
          "h1", "h2", "h3", "h4", "h5", "h6", "section", "article"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
STYLES = {"b": "bold", "strong": "bold", "th": "bold", "i": "italic", "em": "italic",
          "u": "underline", "a": "link", "code": "code", "pre": "code"}
VOID = {"br", "img", "hr", "meta", "link", "input", "col", "wbr", "area", "base",
        "embed", "source", "track"}
HIDDEN = {"style", "script", "head", "title"}


def fragment(raw: bytes) -> str:
    """Cut the copied part out of Windows' "HTML Format" wrapper."""
    start = re.search(rb"StartFragment:(\d+)", raw)
    end = re.search(rb"EndFragment:(\d+)", raw)
    if start and end:
        raw = raw[int(start[1]):int(end[1])]
    return raw.decode("utf-8", "replace")


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.pieces: list[tuple[str, frozenset]] = []
        self.stack: list[tuple[str, frozenset]] = []

    @property
    def styles(self) -> frozenset:
        return self.stack[-1][1] if self.stack else frozenset()

    def _newline(self):
        if self.pieces and not self.pieces[-1][0].endswith("\n"):
            self.pieces.append(("\n", frozenset()))

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self.pieces.append(("\n", frozenset()))
        if tag in BLOCKS:
            self._newline()
        if tag == "li":
            self.pieces.append(("  •  ", frozenset()))
        if tag in ("td", "th") and self.pieces and not self.pieces[-1][0].endswith("\n"):
            self.pieces.append(("\t", frozenset()))
        if tag in VOID:
            return
        styles = set(self.styles)
        if tag in STYLES:
            styles.add(STYLES[tag])
        if tag in HEADINGS:
            styles.add("heading")
        if tag in HIDDEN:
            styles.add("hidden")
        css = (dict(attrs).get("style") or "").lower().replace(" ", "")
        weight = re.search(r"font-weight:(\w+)", css)
        if weight:
            value = weight[1]
            bold = value.startswith("bold") or (value.isdigit() and int(value) >= 600)
            (styles.add if bold else styles.discard)("bold")
        if "font-style:italic" in css:
            styles.add("italic")
        if re.search(r"text-decoration[\w-]*:[^;]*underline", css):
            styles.add("underline")
        if re.search(r"white-space(-collapse)?:(pre|break-spaces)", css) or tag == "pre":
            styles.add("keep-space")
        self.stack.append((tag, frozenset(styles)))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag in BLOCKS:
            self._newline()

    def handle_data(self, data):
        if "hidden" in self.styles:
            return
        if "keep-space" not in self.styles:
            data = re.sub(r"[ \t\r\n]+", " ", data)
            if not self.pieces or self.pieces[-1][0][-1:].isspace():
                data = data.lstrip(" ")
        if data:
            self.pieces.append((data, self.styles - {"keep-space"}))


def parse(raw: bytes) -> list[tuple[str, frozenset]]:
    parser = _Parser()
    parser.feed(fragment(raw))
    parser.close()
    return parser.pieces
