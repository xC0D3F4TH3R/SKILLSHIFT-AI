"""Core data model: a normalised, agent-neutral representation of a skill."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

MAX_NAME_LEN = 64
MAX_DESCRIPTION_LEN = 1024

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(value: str, max_len: int = MAX_NAME_LEN) -> str:
    """Lower-case, hyphen-separated identifier (the Agent Skills ``name`` rules)."""
    slug = _SLUG_RE.sub("-", value.lower()).strip("-")
    slug = slug[:max_len].strip("-")
    return slug or "skill"


def pretty_title(name: str) -> str:
    return " ".join(w.capitalize() for w in re.split(r"[-_\s]+", name) if w)


@dataclass
class Skill:
    """One skill, independent of the agent it was written for."""

    name: str
    description: str
    body: str
    frontmatter: Dict[str, Any] = field(default_factory=dict)
    root: Optional[Path] = None  # directory holding bundled resources
    source: Optional[Path] = None  # the file the skill was read from
    resources: List[Path] = field(default_factory=list)  # relative to ``root``
    category: Optional[str] = None
    globs: List[str] = field(default_factory=list)  # file patterns (from rule formats)
    origin: str = "skill.md"
    warnings: List[str] = field(default_factory=list)

    @property
    def has_resources(self) -> bool:
        return bool(self.resources)
