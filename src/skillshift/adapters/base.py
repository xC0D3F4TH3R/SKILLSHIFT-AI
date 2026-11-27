"""Adapter base classes.

An *adapter* knows how one target agent wants skills laid out on disk. It turns
normalised :class:`~skillshift.model.Skill` objects into a list of
:class:`Artifact` (files to write / copy). Adapters never touch the disk
themselves, which keeps them trivial to test and enables ``--dry-run``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from ..model import Skill

SCOPES = ("project", "user", "custom")


@dataclass
class Artifact:
    """A file the converter wants to create."""

    dest: Path
    text: Optional[str] = None  # write this text ...
    src: Optional[Path] = None  # ... or copy this file
    managed: bool = False  # True => skillshift owns the content, always refresh


@dataclass
class Context:
    """Everything an adapter needs to know about *where* it is writing."""

    root: Path  # base directory (project dir, home dir or --out)
    cwd: Path
    scope: str = "project"
    category: Optional[str] = None
    always_apply: bool = False

    def ref(self, path: Path) -> str:
        """How an agent should refer to ``path`` in prose (relative > ~ > absolute)."""
        path = path.resolve() if path.exists() else path
        for base, prefix in ((self.cwd, ""), (Path.home(), "~/")):
            try:
                rel = path.relative_to(base.resolve()).as_posix()
                return f"{prefix}{rel}" if rel != "." else (prefix.rstrip("/") or ".")
            except ValueError:
                continue
        return path.as_posix()


class Adapter:
    """Describes one target agent."""

    id: str = ""
    label: str = ""
    kind: str = ""  # "native" | "rules" | "single-file"
    blurb: str = ""
    aliases: Tuple[str, ...] = ()
    #: Directory (relative to the root) the agent reads project-level skills from.
    project_subpath: Optional[str] = None
    #: Directory (relative to $HOME) for user-level / global skills.
    user_subpath: Optional[str] = None
    #: Human-readable caveats printed after a conversion.
    notes: Tuple[str, ...] = ()

    # -- scope handling ---------------------------------------------------- #
    def subpath(self, scope: str) -> Optional[str]:
        if scope == "user":
            return self.user_subpath
        if self.project_subpath is not None:
            return self.project_subpath
        return self.user_subpath

    def supports(self, scope: str) -> bool:
        return self.subpath(scope) is not None

    @property
    def default_scope(self) -> str:
        return "project" if self.project_subpath is not None else "user"

    def base_dir(self, ctx: Context) -> Path:
        sub = self.subpath(ctx.scope)
        assert sub is not None, f"{self.id} does not support scope {ctx.scope!r}"
        return ctx.root / sub

    # -- to be implemented ------------------------------------------------- #
    def convert(self, skills: List[Skill], ctx: Context) -> List[Artifact]:
        raise NotImplementedError

    def lint(self, skill: Skill) -> List[str]:
        """Extra, adapter-specific portability warnings for ``skill``."""
        return []


# --------------------------------------------------------------------------- #
# Shared helpers
# --------------------------------------------------------------------------- #


def with_frontmatter(frontmatter_text: str, body: str) -> str:
    body = body.strip("\n")
    return f"---\n{frontmatter_text}---\n\n{body}\n"


def rewrite_resource_paths(body: str, skill: Skill, prefix: str) -> str:
    """Point relative references to bundled files at their new location.

    ``references/api.md`` -> ``<prefix>/references/api.md``. Only top-level
    entries that really exist inside the skill folder are rewritten.
    """
    if not skill.resources:
        return body
    dirs = sorted({p.parts[0] for p in skill.resources if len(p.parts) > 1}, key=len, reverse=True)
    files = sorted(
        {p.parts[0] for p in skill.resources if len(p.parts) == 1}, key=len, reverse=True
    )
    alts = [re.escape(d) + "/" for d in dirs] + [re.escape(f) + r"(?![\w\-]|\.\w)" for f in files]
    if not alts:
        return body
    pattern = re.compile(r"(?<![\w./~\-])(?:\./)?(" + "|".join(alts) + ")")
    return pattern.sub(lambda m: f"{prefix}/{m.group(1)}", body)


_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_HEADING_RE = re.compile(r"^(#{1,6})(\s)")


def shift_headings(body: str, by: int) -> str:
    """Demote Markdown headings by ``by`` levels, ignoring fenced code blocks."""
    if by <= 0:
        return body
    out: List[str] = []
    in_fence = False
    for line in body.split("\n"):
        if _FENCE_RE.match(line):
            in_fence = not in_fence
        elif not in_fence:
            m = _HEADING_RE.match(line)
            if m:
                level = min(6, len(m.group(1)) + by)
                line = "#" * level + line[len(m.group(1)) :]
        out.append(line)
    return "\n".join(out)


def split_title(body: str, fallback_title: str) -> tuple[str, str]:
    """Return ``(h1_line, rest)``; generates the H1 if the body has none."""
    lines = body.strip("\n").split("\n")
    for idx, line in enumerate(lines):
        if line.strip():
            if line.startswith("# "):
                return line, "\n".join(lines[idx + 1 :]).strip("\n")
            break
    return f"# {fallback_title}", body.strip("\n")
