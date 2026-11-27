"""Agents that natively understand the open Agent Skills format.

Claude, Codex, Gemini CLI, Hermes and OpenCode all load a folder containing a
``SKILL.md`` (YAML front matter + Markdown) plus optional ``scripts/``,
``references/`` and ``assets/``. Converting between them is mostly about
putting the folder in the right place and making the front matter strict enough
for the most demanding loader.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

from ..frontmatter import dump_yaml
from ..model import Skill, slugify
from .base import Adapter, Artifact, Context, with_frontmatter

_CLAUDE_ONLY_PATTERNS = [
    (re.compile(r"~?/?\.claude/"), "references Claude's config directory (`.claude/`)"),
    (re.compile(r"\bCLAUDE_[A-Z_]+\b"), "uses a `CLAUDE_*` environment variable"),
    (re.compile(r"\bmcp__\w+"), "uses Claude-style MCP tool names (`mcp__*`)"),
]


class NativeAdapter(Adapter):
    kind = "native"

    def skill_dir(self, skill: Skill, base: Path, ctx: Context) -> Path:
        return base / skill.name

    def build_frontmatter(self, skill: Skill) -> Dict[str, Any]:
        fm: Dict[str, Any] = {"name": skill.name, "description": skill.description}
        for key, value in skill.frontmatter.items():
            fm[key] = value
        return fm

    def convert(self, skills: List[Skill], ctx: Context) -> List[Artifact]:
        base = self.base_dir(ctx)
        artifacts: List[Artifact] = []
        for skill in skills:
            target = self.skill_dir(skill, base, ctx)
            text = with_frontmatter(dump_yaml(self.build_frontmatter(skill)), skill.body)
            artifacts.append(Artifact(target / "SKILL.md", text=text))
            if skill.root is not None:
                for rel in skill.resources:
                    artifacts.append(Artifact(target / rel, src=skill.root / rel))
        return artifacts

    def lint(self, skill: Skill) -> List[str]:
        warnings: List[str] = []
        if self.id != "claude":
            for pattern, message in _CLAUDE_ONLY_PATTERNS:
                if pattern.search(skill.body):
                    warnings.append(f"{message}; this may not exist in {self.label}")
            if "allowed-tools" in skill.frontmatter:
                warnings.append(
                    "`allowed-tools` is Claude-specific and may be ignored by " + self.label
                )
        return warnings


class ClaudeAdapter(NativeAdapter):
    id = "claude"
    label = "Claude (Claude Code / Claude Skills)"
    blurb = "SKILL.md folders in .claude/skills"
    aliases = ("claude-code", "anthropic")
    project_subpath = ".claude/skills"
    user_subpath = ".claude/skills"


class CodexAdapter(NativeAdapter):
    id = "codex"
    label = "OpenAI Codex"
    blurb = "SKILL.md folders in .agents/skills (repo) or ~/.codex/skills (user)"
    aliases = ("openai", "openai-codex")
    project_subpath = ".agents/skills"
    user_subpath = ".codex/skills"
    notes = ("Restart Codex after adding skills so it reloads them.",)


class GeminiAdapter(NativeAdapter):
    id = "gemini"
    label = "Gemini CLI"
    blurb = "SKILL.md folders in .gemini/skills"
    aliases = ("gemini-cli", "google")
    project_subpath = ".gemini/skills"
    user_subpath = ".gemini/skills"


class OpenCodeAdapter(NativeAdapter):
    id = "opencode"
    label = "OpenCode"
    blurb = "SKILL.md folders in .opencode/skill"
    aliases = ("open-code",)
    project_subpath = ".opencode/skill"
    user_subpath = ".config/opencode/skill"


class HermesAdapter(NativeAdapter):
    id = "hermes"
    label = "Hermes Agent (Nous Research)"
    blurb = "SKILL.md folders in ~/.hermes/skills/<category>/<name>"
    aliases = ("hermes-agent", "nous")
    project_subpath = None  # Hermes keeps all skills in ~/.hermes/skills
    user_subpath = ".hermes/skills"
    notes = (
        "Hermes organises skills by category; use --category to choose one "
        "(default: the source sub-folder name, or 'imported').",
        "In a running Hermes session use /reload-skills to refresh the slash commands.",
    )

    def skill_dir(self, skill: Skill, base: Path, ctx: Context) -> Path:
        category = slugify(ctx.category or skill.category or "imported")
        return base / category / skill.name

    def build_frontmatter(self, skill: Skill) -> Dict[str, Any]:
        fm = super().build_frontmatter(skill)
        fm.setdefault("version", "1.0.0")
        return fm
