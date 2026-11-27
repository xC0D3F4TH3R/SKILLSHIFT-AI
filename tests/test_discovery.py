from pathlib import Path

from skillshift.discovery import discover, load_skill_md

from .conftest import make_skill


def test_discovers_all_skills_with_categories(repo: Path):
    skills = discover(repo)
    assert [s.name for s in skills] == ["alpha", "beta"]
    assert [s.category for s in skills] == ["devops", "writing"]


def test_description_folded_and_resources_listed(repo: Path):
    alpha = discover(repo)[0]
    assert alpha.description == "Does alpha things. Use when the user mentions alpha."
    rels = {p.as_posix() for p in alpha.resources}
    assert rels == {"references/guide.md", "scripts/run.py", "forms.md"}


def test_single_skill_dir_and_file(repo: Path):
    d = repo / "skills" / "devops" / "alpha"
    assert [s.name for s in discover(d)] == ["alpha"]
    assert [s.name for s in discover(d / "SKILL.md")] == ["alpha"]


def test_name_normalised_and_missing_description(tmp_path: Path):
    d = tmp_path / "My Skill"
    d.mkdir()
    (d / "SKILL.md").write_text("---\nname: My Skill!\n---\n\nDoes a thing well.\n")
    skill = load_skill_md(d / "SKILL.md")
    assert skill.name == "my-skill"
    assert skill.description == "Does a thing well."
    assert len(skill.warnings) == 2


def test_long_description_truncated(tmp_path: Path):
    d = tmp_path / "x"
    d.mkdir()
    (d / "SKILL.md").write_text(f"---\nname: x\ndescription: {'a' * 2000}\n---\nb\n")
    skill = load_skill_md(d / "SKILL.md")
    assert len(skill.description) == 1024 and skill.description.endswith("...")


def test_reads_cursor_rules(tmp_path: Path):
    rules = tmp_path / ".cursor" / "rules"
    rules.mkdir(parents=True)
    (rules / "py-style.mdc").write_text(
        "---\ndescription: Python style\nglobs: *.py,*.pyi\nalwaysApply: false\n---\n\nUse black.\n"
    )
    (tmp_path / "README.md").write_text("x")
    [skill] = discover(tmp_path)
    assert skill.name == "py-style" and skill.origin == "cursor"
    assert skill.globs == ["*.py", "*.pyi"]
    assert skill.body.strip() == "Use black."


def test_empty_dir(tmp_path: Path):
    assert discover(tmp_path) == []


def test_nested_skill_folders_not_double_counted(tmp_path: Path):
    outer = make_skill(tmp_path, "outer")
    make_skill(outer / "references", "inner")
    assert [s.name for s in discover(tmp_path)] == ["outer"]
