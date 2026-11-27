"""A small, dependency-free YAML front-matter reader/writer.

Agent skills only use a tiny subset of YAML (scalars, quoted strings, folded and
literal block scalars, inline/block lists and one or two levels of nested maps),
so we parse exactly that instead of depending on PyYAML.

Numbers are intentionally kept as strings so a value like ``version: 1.10``
survives a round trip untouched.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Tuple


class FrontmatterError(ValueError):
    """Raised when the front matter cannot be parsed."""


# --------------------------------------------------------------------------- #
# Splitting
# --------------------------------------------------------------------------- #


def split_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    """Split ``text`` into ``(frontmatter_dict, body)``.

    If the text has no (closed) front-matter block, returns ``({}, text)``.
    """
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n")
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = None
    for idx in range(1, len(lines)):
        if lines[idx].rstrip() in ("---", "..."):
            end = idx
            break
    if end is None:
        return {}, text
    raw = "\n".join(lines[1:end])
    body = "\n".join(lines[end + 1 :])
    data = parse_yaml(raw)
    if not isinstance(data, dict):
        raise FrontmatterError("front matter must be a mapping")
    return data, body


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #

_BLOCK_RE = re.compile(r"^[|>][+-]?[0-9]?[+-]?$")
_MAPPING_ITEM_RE = re.compile(r"^[A-Za-z0-9_\-./]+\s*:(\s|$)")


def parse_yaml(text: str) -> Any:
    return _Parser(text).parse()


class _Parser:
    def __init__(self, text: str) -> None:
        self.lines: List[str] = text.replace("\t", "  ").split("\n")
        self.i = 0

    # -- helpers ----------------------------------------------------------- #
    @property
    def n(self) -> int:
        return len(self.lines)

    @staticmethod
    def _indent(line: str) -> int:
        return len(line) - len(line.lstrip(" "))

    def _skip_blank(self) -> None:
        while self.i < self.n:
            stripped = self.lines[self.i].strip()
            if stripped == "" or stripped.startswith("#"):
                self.i += 1
            else:
                break

    # -- entry ------------------------------------------------------------- #
    def parse(self) -> Any:
        self._skip_blank()
        if self.i >= self.n:
            return {}
        node = self._parse_node(self._indent(self.lines[self.i]))
        self._skip_blank()
        if self.i < self.n:
            raise FrontmatterError(f"unexpected content: {self.lines[self.i].strip()!r}")
        return node

    def _parse_node(self, indent: int) -> Any:
        content = self.lines[self.i].strip()
        if content == "-" or content.startswith("- "):
            return self._parse_list(indent)
        return self._parse_map(indent)

    # -- maps -------------------------------------------------------------- #
    def _parse_map(self, indent: int) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        while True:
            self._skip_blank()
            if self.i >= self.n:
                break
            line = self.lines[self.i]
            cur = self._indent(line)
            if cur < indent:
                break
            if cur > indent:
                raise FrontmatterError(f"unexpected indentation: {line!r}")
            content = line.strip()
            if content == "-" or content.startswith("- "):
                break
            key, rest = _split_key(content)
            self.i += 1
            result[key] = self._parse_value(rest, cur)
        return result

    def _parse_value(self, rest: str, cur: int) -> Any:
        if rest == "" or rest.startswith("#"):
            save = self.i
            self._skip_blank()
            if self.i < self.n:
                nxt = self.lines[self.i]
                ni = self._indent(nxt)
                stripped = nxt.strip()
                if ni > cur:
                    return self._parse_node(ni)
                if ni == cur and (stripped == "-" or stripped.startswith("- ")):
                    return self._parse_list(cur)
            self.i = save
            return ""
        if _BLOCK_RE.match(rest):
            return self._parse_block_scalar(rest, cur)
        parts = [rest]
        while self.i < self.n:
            nxt = self.lines[self.i]
            if nxt.strip() and self._indent(nxt) > cur:
                parts.append(nxt.strip())
                self.i += 1
            else:
                break
        return _parse_scalar(" ".join(parts))

    # -- lists ------------------------------------------------------------- #
    def _parse_list(self, indent: int) -> List[Any]:
        items: List[Any] = []
        while True:
            self._skip_blank()
            if self.i >= self.n:
                break
            line = self.lines[self.i]
            cur = self._indent(line)
            content = line.strip()
            if cur != indent or not (content == "-" or content.startswith("- ")):
                break
            rest = content[1:].strip()
            if rest == "":
                self.i += 1
                self._skip_blank()
                if self.i < self.n and self._indent(self.lines[self.i]) > cur:
                    items.append(self._parse_node(self._indent(self.lines[self.i])))
                else:
                    items.append("")
            elif _MAPPING_ITEM_RE.match(rest):
                self.lines[self.i] = " " * (cur + 2) + rest
                items.append(self._parse_map(cur + 2))
            else:
                self.i += 1
                items.append(_parse_scalar(rest))
        return items

    # -- block scalars ----------------------------------------------------- #
    def _parse_block_scalar(self, header: str, cur: int) -> str:
        style = header[0]
        chomp = "-" if "-" in header else ("+" if "+" in header else "")
        lines: List[str] = []
        block_indent = None
        while self.i < self.n:
            line = self.lines[self.i]
            if line.strip() == "":
                lines.append("")
                self.i += 1
                continue
            ind = self._indent(line)
            if block_indent is None:
                if ind <= cur:
                    break
                block_indent = ind
            if ind < block_indent:
                break
            lines.append(line[block_indent:])
            self.i += 1
        trailing = 0
        while lines and lines[-1] == "":
            lines.pop()
            trailing += 1
        if style == "|":
            text = "\n".join(lines)
        else:
            paragraphs: List[str] = []
            buf: List[str] = []
            for ln in lines:
                if ln == "":
                    if buf:
                        paragraphs.append(" ".join(buf))
                        buf = []
                else:
                    buf.append(ln.strip())
            if buf:
                paragraphs.append(" ".join(buf))
            text = "\n".join(paragraphs)
        if text:
            if chomp == "":
                text += "\n"
            elif chomp == "+":
                text += "\n" * (1 + trailing)
        return text


def _split_key(content: str) -> Tuple[str, str]:
    if content[0] in "\"'":
        q = content[0]
        end = content.find(q, 1)
        if end != -1:
            after = content[end + 1 :].lstrip()
            if after.startswith(":"):
                return content[1:end], after[1:].strip()
    m = re.search(r":(?:\s|$)", content)
    if not m:
        raise FrontmatterError(f"cannot parse line: {content!r}")
    return content[: m.start()].strip(), content[m.end() :].strip()


def _find_closing(s: str, quote: str) -> int:
    i = 1
    while i < len(s):
        ch = s[i]
        if quote == '"' and ch == "\\":
            i += 2
            continue
        if ch == quote:
            if quote == "'" and i + 1 < len(s) and s[i + 1] == "'":
                i += 2
                continue
            return i
        i += 1
    return -1


def _split_flow(inner: str) -> List[str]:
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    quote = ""
    i = 0
    while i < len(inner):
        ch = inner[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(inner):
                buf.append(inner[i + 1])
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
            buf.append(ch)
        elif ch in "[{":
            depth += 1
            buf.append(ch)
        elif ch in "]}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return [p for p in parts if p != ""]


def _parse_scalar(s: str) -> Any:
    s = s.strip()
    if not s:
        return ""
    if s[0] == '"':
        end = _find_closing(s, '"')
        if end != -1:
            raw = s[: end + 1]
            try:
                return json.loads(raw)
            except ValueError:
                return raw[1:-1]
        return s
    if s[0] == "'":
        end = _find_closing(s, "'")
        if end != -1:
            return s[1:end].replace("''", "'")
        return s
    if s[0] == "[" and s.endswith("]"):
        return [_parse_scalar(p) for p in _split_flow(s[1:-1])]
    if s[0] == "{" and s.endswith("}"):
        out: Dict[str, Any] = {}
        for part in _split_flow(s[1:-1]):
            k, v = _split_key(part)
            out[k] = _parse_scalar(v)
        return out
    s = re.sub(r"\s+#.*$", "", s)
    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "~"):
        return ""
    return s


# --------------------------------------------------------------------------- #
# Dumping
# --------------------------------------------------------------------------- #

_RESERVED = {"true", "false", "null", "~", "yes", "no", "on", "off", "y", "n"}
_NUMERIC_RE = re.compile(r"^[-+]?(\d[\d_]*)(\.\d+)?([eE][-+]?\d+)?$")
_BAD_START = set("-?:,[]{}#&*!|>'\"%@` ")


def dump_scalar(value: Any, flow: bool = False) -> str:
    """Render a scalar so that any YAML parser reads it back as the same string."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return '""'
    s = str(value)
    if _needs_quotes(s, flow):
        return json.dumps(s, ensure_ascii=False)
    return s


def _needs_quotes(s: str, flow: bool) -> bool:
    if s == "" or s != s.strip():
        return True
    if s[0] in _BAD_START:
        return True
    if s.lower() in _RESERVED or _NUMERIC_RE.match(s):
        return True
    if any(ord(c) < 32 for c in s):
        return True
    if ": " in s or s.endswith(":") or " #" in s:
        return True
    if flow and any(c in s for c in ",[]{}"):
        return True
    return False


def dump_yaml(data: Dict[str, Any], indent: int = 0) -> str:
    """Serialise a mapping into block-style YAML (no trailing newline stripped)."""
    pad = " " * indent
    out: List[str] = []
    for key, value in data.items():
        k = dump_scalar(key)
        if isinstance(value, dict):
            if not value:
                out.append(f"{pad}{k}: {{}}")
            else:
                out.append(f"{pad}{k}:")
                out.append(dump_yaml(value, indent + 2).rstrip("\n"))
        elif isinstance(value, (list, tuple)):
            if all(not isinstance(v, (dict, list, tuple)) for v in value):
                inner = ", ".join(dump_scalar(v, flow=True) for v in value)
                out.append(f"{pad}{k}: [{inner}]")
            else:
                out.append(f"{pad}{k}: {json.dumps(value, ensure_ascii=False)}")
        else:
            out.append(f"{pad}{k}: {dump_scalar(value)}")
    return "\n".join(out) + "\n"
