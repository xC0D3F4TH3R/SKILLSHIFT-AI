import subprocess
import sys
from pathlib import Path

from skillshift.cli import main


def test_agents_lists_hermes(capsys):
    assert main(["agents"]) == 0
    assert "hermes" in capsys.readouterr().out


def test_inspect(repo: Path, capsys):
    assert main(["inspect", str(repo)]) == 0
    out = capsys.readouterr().out
    assert "alpha" in out and "2 skill(s) found" in out


def test_convert_end_to_end(repo: Path, tmp_path: Path, capsys):
    out = tmp_path / "out"
    code = main(["convert", str(repo), "--to", "hermes", "--out", str(out), "-y"])
    assert code == 0
    assert (out / ".hermes/skills/devops/alpha/SKILL.md").is_file()
    assert "Converted 2 skill(s)" in capsys.readouterr().out


def test_only_and_exclude(repo: Path, tmp_path: Path):
    out = tmp_path / "out"
    main(["convert", str(repo), "-t", "claude", "-o", str(out), "--only", "alpha", "-y"])
    assert (out / ".claude/skills/alpha").is_dir() and not (out / ".claude/skills/beta").exists()


def test_unknown_agent_and_missing_source(repo: Path, tmp_path: Path, capsys):
    assert main(["convert", str(repo), "-t", "nope", "-y"]) == 1
    assert "Unknown agent" in capsys.readouterr().err
    assert main(["convert", str(tmp_path / "missing"), "-t", "claude", "-y"]) == 1


def test_missing_target_non_interactive(repo: Path, capsys):
    assert main(["convert", str(repo), "-y"]) == 2


def test_no_skills_found(tmp_path: Path, capsys):
    assert main(["convert", str(tmp_path), "-t", "claude", "-y"]) == 1
    assert "no skills found" in capsys.readouterr().err


def test_user_scope_unsupported(repo: Path, capsys):
    assert main(["convert", str(repo), "-t", "cursor", "--global", "-y"]) == 1
    assert "no user-level" in capsys.readouterr().err


def test_dry_run_flag(repo: Path, tmp_path: Path, capsys):
    out = tmp_path / "o"
    assert main(["convert", str(repo), "-t", "claude", "-o", str(out), "-n"]) == 0
    assert "Would convert" in capsys.readouterr().out and not out.exists()


def test_git_clone_source(repo: Path, tmp_path: Path, capsys):
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
        "PATH": __import__("os").environ["PATH"],
        "HOME": str(tmp_path),
    }
    for cmd in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
        subprocess.run(["git", *cmd], cwd=repo, check=True, env=env)
    out = tmp_path / "out"
    assert main(["convert", repo.as_uri(), "-t", "claude", "-o", str(out), "-y"]) == 0
    assert (out / ".claude/skills/alpha/SKILL.md").is_file()


def test_module_entrypoint():
    proc = subprocess.run(
        [sys.executable, "-m", "skillshift", "--version"], capture_output=True, text=True
    )
    assert proc.returncode == 0 and "skillshift" in proc.stdout


def test_interactive_wizard(repo: Path, tmp_path: Path, monkeypatch, capsys):
    """source -> pick agent (1 = Hermes) -> confirm."""
    from pathlib import Path as P

    answers = iter([str(repo), "1", "y"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(P, "home", classmethod(lambda cls: tmp_path))
    from skillshift.cli import cmd_wizard

    assert cmd_wizard() == 0
    assert (tmp_path / ".hermes/skills/devops/alpha/SKILL.md").is_file()
    out = capsys.readouterr().out
    assert "Which agent do you want" in out and "Hermes" in out


def test_interactive_scope_choice_for_project_agents(repo: Path, tmp_path: Path, monkeypatch):
    """Claude supports project + global: choose 'custom dir' (3) and give a path."""
    from pathlib import Path as P

    out_dir = tmp_path / "custom"
    answers = iter([str(repo), "2", "3", str(out_dir), "y"])  # source, claude, custom, dir, ok
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr(P, "home", classmethod(lambda cls: tmp_path))
    from skillshift.cli import cmd_wizard

    assert cmd_wizard() == 0
    assert (out_dir / ".claude/skills/alpha/SKILL.md").is_file()
