"""Agents that use flat, rule-style Markdown files instead of skill folders.

A skill becomes one rule file whose front matter tells the agent *when* to load
it (the skill's ``description`` becomes the activation hint). Bundled files
(``references/``, ``scripts/`` ...) are copied next to the rules and every
relative link in the body is rewritten to point at the new location.
"""

from __future__ import annotations

from typing import Dict, List

from ..frontmatter import dump_scalar, dump_yaml
from ..model import Skill, pretty_title
from .base import (
    Adapter,
    Artifact,
    Context,
    rewrite_resource_paths,
    split_title,
    with_frontmatter,
)


class RuleAdapter(Adapter):
    kind = "rules"
    file_ext = ".md"
    #: Where bundled resources go, relative to the root (kept out of the rules
    #: directory so the agent does not mistake reference docs for rules).
    resources_subpath = ".skills/resources"

    # -- hooks ------------------------------------------------------------- #
    def header(self, skill: Skill, ctx: Context) -> str:
        """Front-matter text (including trailing newline) or empty string."""
        return ""

    # -- shared implementation -------------------------------------------- #
    def extras(self, skill: Skill) -> List[str]:
        """Extra paragraphs placed between the title and the skill body."""
        return []

    def render_body(self, skill: Skill, prefix: str) -> str:
        body = rewrite_resource_paths(skill.body.strip("\n"), skill, prefix)
        title, rest = split_title(body, pretty_title(skill.name))
        parts: List[str] = [title]
        parts.extend(self.extras(skill))
        if skill.has_resources:
            parts.append(f"> Bundled files for this skill live in `{prefix}/`.")
        if rest:
            parts.append(rest)
        return "\n\n".join(parts)

    def convert(self, skills: List[Skill], ctx: Context) -> List[Artifact]:
        rules_dir = self.base_dir(ctx)
        artifacts: List[Artifact] = []
        for skill in skills:
            res_dir = ctx.root / self.resources_subpath / skill.name
            prefix = ctx.ref(res_dir)
            header = self.header(skill, ctx)
            body = self.render_body(skill, prefix)
            text = with_frontmatter(header, body) if header else body.strip("\n") + "\n"
            artifacts.append(Artifact(rules_dir / f"{skill.name}{self.file_ext}", text=text))
            if skill.root is not None:
                for rel in skill.resources:
                    artifacts.append(Artifact(res_dir / rel, src=skill.root / rel))
        return artifacts

    def lint(self, skill: Skill) -> List[str]:
        warnings: List[str] = []
        if any(p.parts[0] == "scripts" for p in skill.resources):
            warnings.append(
                f"bundled scripts were copied, but {self.label} will only run them if the "
                "agent is allowed to execute commands"
            )
        if "allowed-tools" in skill.frontmatter:
            warnings.append(f"`allowed-tools` has no equivalent in {self.label} and was dropped")
        return warnings


class CursorAdapter(RuleAdapter):
    id = "cursor"
    label = "Cursor"
    blurb = ".cursor/rules/<name>.mdc (agent-requested rules)"
    file_ext = ".mdc"
    project_subpath = ".cursor/rules"
    user_subpath = None
    resources_subpath = ".cursor/skill-resources"
    notes = ("Cursor picks these up automatically; use --always-apply to load them in every chat.",)

    def header(self, skill: Skill, ctx: Context) -> str:
        lines = [f"description: {dump_scalar(skill.description)}"]
        lines.append(f"globs: {','.join(skill.globs)}" if skill.globs else "globs:")
        lines.append(f"alwaysApply: {'true' if ctx.always_apply else 'false'}")
        return "\n".join(lines) + "\n"


class WindsurfAdapter(RuleAdapter):
    id = "windsurf"
    label = "Windsurf"
    blurb = ".windsurf/rules/<name>.md (model-decision rules)"
    project_subpath = ".windsurf/rules"
    user_subpath = None
    resources_subpath = ".windsurf/skill-resources"
    notes = ("Windsurf limits rule files to ~12,000 characters; long skills may be truncated.",)

    def header(self, skill: Skill, ctx: Context) -> str:
        fm: Dict[str, object] = {}
        if ctx.always_apply:
            fm["trigger"] = "always_on"
        elif skill.globs:
            fm["trigger"] = "glob"
            fm["globs"] = ",".join(skill.globs)
        else:
            fm["trigger"] = "model_decision"
        fm["description"] = skill.description
        return dump_yaml(fm)


class CopilotAdapter(RuleAdapter):
    id = "copilot"
    label = "GitHub Copilot"
    blurb = ".github/instructions/<name>.instructions.md"
    aliases = ("github-copilot", "vscode")
    file_ext = ".instructions.md"
    project_subpath = ".github/instructions"
    user_subpath = None
    resources_subpath = ".github/skill-resources"

    def header(self, skill: Skill, ctx: Context) -> str:
        fm: Dict[str, object] = {"description": skill.description}
        if skill.globs:
            fm["applyTo"] = ",".join(skill.globs)
        elif ctx.always_apply:
            fm["applyTo"] = "**"
        return dump_yaml(fm)


class ClineAdapter(RuleAdapter):
    id = "cline"
    label = "Cline / Roo Code"
    blurb = ".clinerules/<name>.md"
    aliases = ("roo", "roo-code")
    project_subpath = ".clinerules"
    user_subpath = "Documents/Cline/Rules"
    resources_subpath = ".clinerules-resources"
    notes = ("Cline loads every file in .clinerules on each task - keep the skill set small.",)

    def extras(self, skill: Skill) -> List[str]:
        return [f"_Apply this rule when: {skill.description}_"]


class AiderAdapter(RuleAdapter):
    id = "aider"
    label = "Aider"
    blurb = ".aider/conventions/<name>.md (load with `read:`)"
    project_subpath = ".aider/conventions"
    user_subpath = ".aider/conventions"
    resources_subpath = ".aider/skill-resources"
    notes = (
        "Tell Aider to load the conventions, e.g. in .aider.conf.yml:\n"
        "      read: [.aider/conventions/<name>.md]",
    )

    def extras(self, skill: Skill) -> List[str]:
        return [f"_Use when: {skill.description}_"]
