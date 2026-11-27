from pathlib import Path

import pytest

SKILL_MD = """---
name: {name}
description: >
  Does {name} things.
  Use when the user mentions {name}.
license: MIT
allowed-tools: [Read, Bash]
---

# {title}

See `references/guide.md` and run `python scripts/run.py`. Also read forms.md.

## Details

Some details.
"""


def make_skill(root: Path, name: str, category: str = "") -> Path:
    d = root / category / name if category else root / name
    (d / "references").mkdir(parents=True)
    (d / "scripts").mkdir()
    (d / "SKILL.md").write_text(SKILL_MD.format(name=name, title=name.title()))
    (d / "references" / "guide.md").write_text("# Guide\n")
    (d / "scripts" / "run.py").write_text("print('hi')\n")
    (d / "forms.md").write_text("forms\n")
    return d


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small skills repo with two categories."""
    root = tmp_path / "repo"
    make_skill(root / "skills", "alpha", "devops")
    make_skill(root / "skills", "beta", "writing")
    (root / "README.md").write_text("# repo\n")
    return root
