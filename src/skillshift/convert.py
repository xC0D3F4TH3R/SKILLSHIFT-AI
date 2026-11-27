"""Turn skills + an adapter into files on disk."""

from __future__ import annotations

import dataclasses
import filecmp
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from .adapters import Adapter, Artifact, Context
from .model import Skill, slugify


@dataclass
class FileResult:
    path: Path
    status: str  # written | overwritten | unchanged | skipped


@dataclass
class Report:
    adapter: str
    skills: List[str] = field(default_factory=list)
    results: List[FileResult] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    dry_run: bool = False

    def count(self, *statuses: str) -> int:
        return sum(1 for r in self.results if r.status in statuses)


def prepare_skills(skills: List[Skill], adapter: Adapter, report: Report) -> List[Skill]:
    """Make names unique, collect portability warnings."""
    seen = {}
    prepared: List[Skill] = []
    for skill in skills:
        name = skill.name
        if name in seen:
            seen[name] += 1
            new_name = slugify(f"{name}-{seen[name]}")
            report.warnings.append(f"{name}: duplicate name, renamed to {new_name!r}")
            skill = dataclasses.replace(skill, name=new_name)
        else:
            seen[name] = 1
        for w in skill.warnings:
            report.warnings.append(f"{skill.name}: {w}")
        for w in adapter.lint(skill):
            report.warnings.append(f"{skill.name}: {w}")
        prepared.append(skill)
    return prepared


def convert_skills(
    skills: List[Skill],
    adapter: Adapter,
    ctx: Context,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> Report:
    report = Report(adapter=adapter.id, dry_run=dry_run)
    prepared = prepare_skills(skills, adapter, report)
    report.skills = [s.name for s in prepared]
    artifacts = adapter.convert(prepared, ctx)
    report.results = apply_artifacts(artifacts, force=force, dry_run=dry_run)
    return report


def apply_artifacts(
    artifacts: List[Artifact], *, force: bool = False, dry_run: bool = False
) -> List[FileResult]:
    import shutil

    results: List[FileResult] = []
    for art in artifacts:
        exists = art.dest.exists()
        if art.text is not None:
            data = art.text.encode("utf-8")
            same = exists and art.dest.is_file() and art.dest.read_bytes() == data
        else:
            assert art.src is not None
            same = exists and art.dest.is_file() and filecmp.cmp(art.src, art.dest, shallow=False)

        if same:
            results.append(FileResult(art.dest, "unchanged"))
            continue
        if exists and not (force or art.managed):
            results.append(FileResult(art.dest, "skipped"))
            continue

        status = "overwritten" if exists else "written"
        if not dry_run:
            art.dest.parent.mkdir(parents=True, exist_ok=True)
            if art.text is not None:
                art.dest.write_bytes(data)
            else:
                shutil.copy2(art.src, art.dest)
        results.append(FileResult(art.dest, status))
    return results
