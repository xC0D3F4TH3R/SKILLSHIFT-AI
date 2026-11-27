# Contributing to skillshift

Thanks for helping! The most valuable contributions are **new or corrected agent adapters**,
because agent skill formats change fast.

## Setup

```bash
git clone https://github.com/OWNER/skillshift && cd skillshift
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest && ruff check . && ruff format --check .
```

## Adding a new agent

Adapters live in `src/skillshift/adapters/`. They never touch the disk - they return a list of
`Artifact`s (files to write or copy), which keeps them easy to test.

**1. The agent reads `SKILL.md` folders** - subclass `NativeAdapter` (`native.py`):

```python
class MyAgentAdapter(NativeAdapter):
    id = "myagent"  # value for --to
    label = "My Agent"
    blurb = "SKILL.md folders in .myagent/skills"
    aliases = ("my-agent",)
    project_subpath = ".myagent/skills"  # relative to the project root (None = no project scope)
    user_subpath = ".myagent/skills"  # relative to $HOME          (None = no global scope)
```

**2. The agent reads flat rule files** - subclass `RuleAdapter` (`rules.py`) and implement
`header()` to emit the front matter that tells the agent when to load the rule.

**3. Register it** in `adapters/__init__.py` (`_ADAPTERS`), then:

- add a row to the table in `README.md`,
- add a test in `tests/test_adapters.py` (every registered adapter is already exercised by
  `test_every_adapter_converts`),
- add a line to `CHANGELOG.md`.

Please link the agent's official documentation for the layout in your pull request.

## Guidelines

- Keep the runtime **dependency-free** (standard library only).
- Never silently change the *meaning* of a skill - warn instead (see `lint()` on adapters).
- Run `ruff format .` before committing; CI checks formatting and lint.
- One logical change per pull request, with tests.

## Reporting bugs

Use the issue templates. For a conversion bug, include the source `SKILL.md` front matter (redact
anything private), the command you ran, and what you expected.
