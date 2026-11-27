"""Agents that read one instruction file (``AGENTS.md``) instead of many skills."""

from __future__ import annotations

from typing import List

from ..model import Skill, pretty_title
from .base import (
    Adapter,
    Artifact,
    Context,
    rewrite_resource_paths,
    shift_headings,
    split_title,
)

PREAMBLE = (
    "# Agent Instructions\n\n"
    "The sections below were imported with skillshift. "
    "When a task matches a skill's *Use when* line, follow that section.\n"
)


def _markers(name: str):
    return f"<!-- skillshift:begin {name} -->", f"<!-- skillshift:end {name} -->"


class AgentsMdAdapter(Adapter):
    id = "agents-md"
    label = "AGENTS.md (Codex, Amp, Jules, Zed, ...)"
    kind = "single-file"
    blurb = "all skills merged into one AGENTS.md (re-runnable)"
    aliases = ("agents", "agentsmd")
    project_subpath = ""  # the file lives directly in the root
    user_subpath = None
    notes = (
        "Skills are merged between <!-- skillshift --> markers, so re-running updates "
        "them in place and never touches the rest of your AGENTS.md.",
        "AGENTS.md is always loaded; very large skills will cost context on every request.",
    )
    resources_subpath = ".agents/skill-resources"

    def convert(self, skills: List[Skill], ctx: Context) -> List[Artifact]:
        dest = ctx.root / "AGENTS.md"
        text = dest.read_text(encoding="utf-8") if dest.exists() else PREAMBLE
        artifacts: List[Artifact] = []
        for skill in skills:
            res_dir = ctx.root / self.resources_subpath / skill.name
            prefix = ctx.ref(res_dir)
            body = rewrite_resource_paths(skill.body.strip("\n"), skill, prefix)
            _, body = split_title(body, "")  # the section heading replaces the H1
            body = shift_headings(body, 1)
            lines = [
                f"## Skill: {pretty_title(skill.name)} (`{skill.name}`)",
                "",
                f"**Use when:** {skill.description}",
                "",
            ]
            if skill.has_resources:
                lines += [f"Bundled files: `{prefix}/`", ""]
            lines.append(body)
            block = "\n".join(lines).rstrip("\n")
            text = _upsert_block(text, skill.name, block)
            if skill.root is not None:
                for rel in skill.resources:
                    artifacts.append(Artifact(res_dir / rel, src=skill.root / rel))
        artifacts.insert(0, Artifact(dest, text=text, managed=True))
        return artifacts


def _upsert_block(document: str, name: str, block: str) -> str:
    begin, end = _markers(name)
    wrapped = f"{begin}\n{block}\n{end}"
    start = document.find(begin)
    if start != -1:
        stop = document.find(end, start)
        if stop != -1:
            return document[:start] + wrapped + document[stop + len(end) :]
    return document.rstrip("\n") + "\n\n" + wrapped + "\n"
