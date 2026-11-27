"""Find and load skills from a directory, a single file or a git repository."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from .frontmatter import FrontmatterError, split_frontmatter
from .model import MAX_DESCRIPTION_LEN, Skill, slugify

SKILL_FILE = "SKILL.md"

# Directories never worth descending into.
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache"}
# Files / dirs never copied as bundled resources.
SKIP_RESOURCE_DIRS = SKIP_DIRS | {".github", ".idea", ".vscode"}
SKIP_RESOURCE_FILES = {".DS_Store", "Thumbs.db"}

# Rule-style formats we can also read (so any-agent -> any-agent works).
RULE_SOURCES: List[Tuple[str, Tuple[str, ...], str]] = [
    (".cursor/rules", (".mdc", ".md"), "cursor"),
    (".windsurf/rules", (".md",), "windsurf"),
    (".clinerules", (".md",), "cline"),
    (".github/instructions", (".md",), "copilot"),
    (".aider/conventions", (".md",), "aider"),
]


# Container folders that say nothing about a skill's topic.
GENERIC_PARENTS = {
    "skills",
    "skill",
    "plugins",
    "rules",
    ".claude",
    ".agents",
    ".codex",
    ".gemini",
    ".opencode",
    ".hermes",
    ".github",
    ".cursor",
    ".windsurf",
    "src",
    "packages",
}


class DiscoveryError(Exception):
    pass


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #


def discover(path: Path) -> List[Skill]:
    """Return every skill found at ``path`` (file or directory)."""
    path = path.expanduser().resolve()
    if not path.exists():
        raise DiscoveryError(f"Path does not exist: {path}")

    if path.is_file():
        if path.name == SKILL_FILE:
            return [load_skill_md(path, scan_root=path.parent)]
        origin = _origin_for_rule_file(path)
        return [load_rule_file(path, origin)]

    skills: List[Skill] = []
    if (path / SKILL_FILE).is_file():
        skills.append(load_skill_md(path / SKILL_FILE, scan_root=path))
    else:
        for skill_md in _walk_for_skills(path):
            skills.append(load_skill_md(skill_md, scan_root=path))

    if not skills:
        skills = _discover_rule_files(path)
    return skills


# --------------------------------------------------------------------------- #
# SKILL.md
# --------------------------------------------------------------------------- #


def _walk_for_skills(root: Path) -> Iterable[Path]:
    found: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        if SKILL_FILE in filenames:
            found.append(Path(dirpath) / SKILL_FILE)
            dirnames[:] = []  # a skill folder never contains other skills
    return sorted(found)


def load_skill_md(skill_md: Path, scan_root: Optional[Path] = None) -> Skill:
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    warnings: List[str] = []
    try:
        fm, body = split_frontmatter(text)
    except FrontmatterError as exc:
        warnings.append(f"could not parse front matter ({exc}); treating whole file as body")
        fm, body = {}, text

    root = skill_md.parent
    raw_name = str(fm.get("name") or root.name)
    name = slugify(raw_name)
    if name != raw_name:
        warnings.append(f"name {raw_name!r} normalised to {name!r}")

    description = _clean_description(fm.get("description"), body, warnings)

    category = None
    if scan_root is not None and root != scan_root:
        parent = root.parent
        if parent != scan_root and parent.name and parent.name.lower() not in GENERIC_PARENTS:
            category = slugify(parent.name)

    skill = Skill(
        name=name,
        description=description,
        body=body.strip("\n") + "\n",
        frontmatter={k: v for k, v in fm.items() if k not in ("name", "description")},
        root=root,
        source=skill_md,
        resources=_list_resources(root),
        category=category,
        origin="skill.md",
        warnings=warnings,
    )
    return skill


def _list_resources(root: Path) -> List[Path]:
    out: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_RESOURCE_DIRS)
        for fname in sorted(filenames):
            if fname in SKIP_RESOURCE_FILES or fname.endswith((".pyc", ".pyo")):
                continue
            full = Path(dirpath) / fname
            rel = full.relative_to(root)
            if rel == Path(SKILL_FILE):
                continue
            if full.is_symlink() and not full.exists():
                continue
            out.append(rel)
    return out


def _clean_description(value: object, body: str, warnings: List[str]) -> str:
    text = " ".join(str(value).split()) if value else ""
    if not text:
        text = _first_paragraph(body)
        warnings.append("missing `description`; derived one from the body (please review)")
    if len(text) > MAX_DESCRIPTION_LEN:
        text = text[: MAX_DESCRIPTION_LEN - 3].rstrip() + "..."
        warnings.append(f"description longer than {MAX_DESCRIPTION_LEN} chars; truncated")
    return text


def _first_paragraph(body: str) -> str:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith(("#", "```", "---", "<!--")):
            return " ".join(stripped.split())[:300]
    return "Imported skill."


# --------------------------------------------------------------------------- #
# Rule-style sources (Cursor, Windsurf, Cline, Copilot, Aider)
# --------------------------------------------------------------------------- #


def _discover_rule_files(root: Path) -> List[Skill]:
    skills: List[Skill] = []
    # ``root`` may be a project dir or the rules dir itself.
    candidates: List[Tuple[Path, Tuple[str, ...], str]] = []
    for rel, exts, origin in RULE_SOURCES:
        d = root / rel
        if d.is_dir():
            candidates.append((d, exts, origin))
        elif root.as_posix().endswith(rel):
            candidates.append((root, exts, origin))
    for directory, exts, origin in candidates:
        for dirpath, dirnames, filenames in os.walk(directory):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for fname in sorted(filenames):
                if fname.endswith(exts):
                    skills.append(load_rule_file(Path(dirpath) / fname, origin))
    return skills


def _origin_for_rule_file(path: Path) -> str:
    posix = path.as_posix()
    if path.suffix == ".mdc" or ".cursor/" in posix:
        return "cursor"
    if ".windsurf/" in posix:
        return "windsurf"
    if ".clinerules" in posix:
        return "cline"
    if posix.endswith(".instructions.md") or ".github/instructions" in posix:
        return "copilot"
    return "markdown"


def load_rule_file(path: Path, origin: str) -> Skill:
    text = path.read_text(encoding="utf-8", errors="replace")
    warnings: List[str] = []
    try:
        fm, body = split_frontmatter(text)
    except FrontmatterError:
        fm, body = {}, text
    stem = path.name
    for suffix in (".instructions.md", ".mdc", ".md"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    name = slugify(stem)

    description = _clean_description(fm.get("description"), body, warnings)
    if not fm.get("description"):
        warnings[-1] = "rule has no `description`; derived one from its content (please review)"

    globs = _as_globs(fm.get("globs") or fm.get("applyTo"))
    return Skill(
        name=name,
        description=description,
        body=body.strip("\n") + "\n",
        frontmatter={},
        root=None,
        source=path,
        resources=[],
        globs=globs,
        origin=origin,
        warnings=warnings,
    )


def _as_globs(value: object) -> List[str]:
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        items = [str(v) for v in value]
    else:
        items = [p.strip() for p in str(value).split(",")]
    return [g.strip().strip("\"'") for g in items if g.strip()]
