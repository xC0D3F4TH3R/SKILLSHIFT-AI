from pathlib import Path

import pytest

from skillshift.adapters import Context, all_adapters, get_adapter
from skillshift.convert import convert_skills
from skillshift.discovery import discover
from skillshift.frontmatter import split_frontmatter


def run(repo: Path, out: Path, target: str, **kw):
    adapter = get_adapter(target)
    ctx = Context(root=out, cwd=out, scope="custom", **kw.pop("ctx", {}))
    report = convert_skills(discover(repo), adapter, ctx, **kw)
    return adapter, report


def test_get_adapter_aliases_and_errors():
    assert get_adapter("Claude-Code").id == "claude"
    assert get_adapter("hermes_agent").id == "hermes"
    with pytest.raises(KeyError):
        get_adapter("nope")


def test_every_adapter_converts(repo: Path, tmp_path: Path):
    for adapter in all_adapters():
        out = tmp_path / adapter.id
        _, report = run(repo, out, adapter.id)
        assert report.count("written") > 0, adapter.id
        assert report.count("skipped") == 0


def test_hermes_layout_and_frontmatter(repo: Path, tmp_path: Path):
    run(repo, tmp_path, "hermes")
    skill_md = tmp_path / ".hermes/skills/devops/alpha/SKILL.md"
    assert skill_md.is_file()
    assert (tmp_path / ".hermes/skills/writing/beta/scripts/run.py").is_file()
    fm, body = split_frontmatter(skill_md.read_text())
    assert fm["name"] == "alpha" and fm["version"] == "1.0.0"
    assert fm["description"] == "Does alpha things. Use when the user mentions alpha."
    assert "references/guide.md" in body  # native: paths untouched


def test_hermes_category_override(repo: Path, tmp_path: Path):
    run(repo, tmp_path, "hermes", ctx={"category": "My Stuff"})
    assert (tmp_path / ".hermes/skills/my-stuff/alpha/SKILL.md").is_file()


def test_codex_and_claude_native(repo: Path, tmp_path: Path):
    run(repo, tmp_path / "c", "codex")
    run(repo, tmp_path / "k", "claude")
    assert (tmp_path / "c/.agents/skills/alpha/SKILL.md").is_file()
    assert (tmp_path / "k/.claude/skills/beta/references/guide.md").is_file()


def test_cursor_rule_rewrites_paths(repo: Path, tmp_path: Path):
    run(repo, tmp_path, "cursor")
    text = (tmp_path / ".cursor/rules/alpha.mdc").read_text()
    fm, body = split_frontmatter(text)
    assert fm["alwaysApply"] is False
    assert "`.cursor/skill-resources/alpha/references/guide.md`" in body
    assert "python .cursor/skill-resources/alpha/scripts/run.py" in body
    assert "read .cursor/skill-resources/alpha/forms.md." in body
    assert (tmp_path / ".cursor/skill-resources/alpha/forms.md").is_file()


def test_cursor_always_apply(repo: Path, tmp_path: Path):
    run(repo, tmp_path, "cursor", ctx={"always_apply": True})
    fm, _ = split_frontmatter((tmp_path / ".cursor/rules/alpha.mdc").read_text())
    assert fm["alwaysApply"] is True


def test_windsurf_and_copilot_headers(repo: Path, tmp_path: Path):
    run(repo, tmp_path, "windsurf")
    run(repo, tmp_path, "copilot")
    fm, _ = split_frontmatter((tmp_path / ".windsurf/rules/alpha.md").read_text())
    assert fm["trigger"] == "model_decision"
    fm, _ = split_frontmatter((tmp_path / ".github/instructions/alpha.instructions.md").read_text())
    assert "applyTo" not in fm and fm["description"].startswith("Does alpha")


def test_agents_md_is_idempotent_and_preserves_user_content(repo: Path, tmp_path: Path):
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# My project\n\nHand-written rules.\n")
    run(repo, tmp_path, "agents-md")
    first = agents.read_text()
    assert first.startswith("# My project") and "Hand-written rules." in first
    assert first.count("skillshift:begin") == 2
    _, report = run(repo, tmp_path, "agents-md")
    assert agents.read_text() == first
    assert report.count("written", "overwritten") == 0


def test_existing_files_skipped_without_force(repo: Path, tmp_path: Path):
    run(repo, tmp_path, "claude")
    target = tmp_path / ".claude/skills/alpha/SKILL.md"
    target.write_text("edited")
    _, report = run(repo, tmp_path, "claude")
    assert target.read_text() == "edited" and report.count("skipped") == 1
    _, report = run(repo, tmp_path, "claude", force=True)
    assert target.read_text() != "edited" and report.count("overwritten") == 1


def test_dry_run_writes_nothing(repo: Path, tmp_path: Path):
    _, report = run(repo, tmp_path, "hermes", dry_run=True)
    assert report.count("written") > 0
    assert not (tmp_path / ".hermes").exists()


def test_warnings_for_claude_specific_content(tmp_path: Path):
    d = tmp_path / "s"
    d.mkdir()
    (d / "SKILL.md").write_text(
        "---\nname: s\ndescription: d\nallowed-tools: [Read]\n---\n"
        "Copy to ~/.claude/skills and use mcp__foo.\n"
    )
    _, report = run(d, tmp_path / "out", "hermes")
    joined = "\n".join(report.warnings)
    assert ".claude/" in joined and "mcp__" in joined and "allowed-tools" in joined
    _, report = run(d, tmp_path / "out2", "claude")
    assert report.warnings == []


def test_duplicate_names_are_renamed(tmp_path: Path):
    for sub in ("a", "b"):
        d = tmp_path / sub / "same"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("---\nname: same\ndescription: d\n---\nx\n")
    _, report = run(tmp_path, tmp_path / "out", "claude")
    assert report.skills == ["same", "same-2"]


def test_round_trip_rule_to_native(repo: Path, tmp_path: Path):
    run(repo, tmp_path / "step1", "cursor")
    [alpha, _beta] = discover(tmp_path / "step1")
    assert alpha.origin == "cursor" and alpha.name == "alpha"
    run(tmp_path / "step1", tmp_path / "step2", "hermes")
    assert (tmp_path / "step2/.hermes/skills/imported/alpha/SKILL.md").is_file()
