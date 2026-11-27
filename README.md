# skillshift

[![CI](https://github.com/OWNER/skillshift/actions/workflows/ci.yml/badge.svg)](https://github.com/OWNER/skillshift/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Convert AI agent skills from one agent to another.**
Point it at a skills folder or a whole GitHub repo, pick the agent you want
(Hermes, Claude, Codex, Gemini CLI, Cursor, Windsurf, Copilot, Cline, Aider, AGENTS.md ...)
and it rewrites every skill into that agent's native layout.

```text
$ skillshift
skillshift 0.1.0 - convert AI agent skills between agents

Skills source (folder, SKILL.md, GitHub 'user/repo' or git URL) [.]: anthropics/skills
Cloning https://github.com/anthropics/skills.git ...
Found 17 skill(s): algorithmic-art, brand-guidelines, canvas-design, ...
Which agent do you want to convert the skills for?
   1) Hermes Agent (Nous Research)       SKILL.md folders in ~/.hermes/skills/<category>/<name>
   2) Claude (Claude Code / Claude Skills) SKILL.md folders in .claude/skills
   3) OpenAI Codex                       SKILL.md folders in .agents/skills (repo) or ~/.codex/skills (user)
   ...
Choose 1-11 [1]: 1
Convert 17 skill(s) to Hermes Agent (Nous Research) in /home/me/.hermes/skills? [Y/n]: y

✔ Converted 17 skill(s) for Hermes Agent (Nous Research)
```

- **Zero dependencies** - pure Python standard library, Python 3.9+.
- **Whole repos** - recursively finds every `SKILL.md`, keeps `scripts/`, `references/`, `assets/`.
- **Any direction** - reads `SKILL.md` folders *and* Cursor / Windsurf / Cline / Copilot / Aider rule files.
- **Safe** - never overwrites without `--force`, `--dry-run` shows exactly what would happen.
- **Honest** - warns when a skill relies on Claude-only things (`.claude/` paths, `allowed-tools`, `mcp__*`).

## Install

```bash
# recommended
pipx install skillshift

# or straight from GitHub
pipx install git+https://github.com/OWNER/skillshift

# or without installing
pipx run skillshift convert ./my-skills --to hermes
```

## Usage

### Interactive

Run `skillshift` with no arguments. It asks for the source, the target agent and where to install.

### One-liners

```bash
# Convert a local skills folder for Hermes (installs into ~/.hermes/skills/<category>/<name>)
skillshift convert ./skills --to hermes

# Convert a GitHub repo for Codex, into the current project (.agents/skills)
skillshift convert anthropics/skills --to codex

# Install globally instead of into the project
skillshift convert ./skills --to claude --global

# Cursor rules for just two skills, preview only
skillshift convert ./skills --to cursor --only pdf,docx --dry-run

# Put everything in a custom directory
skillshift convert ./skills --to gemini --out ./build

# See what a repo contains before converting
skillshift inspect anthropics/skills

# List supported agents
skillshift agents
```

### Options

| Option | Meaning |
| --- | --- |
| `-t, --to AGENT` | Target agent (omit to be asked). |
| `-o, --out DIR` | Root directory to write into. The agent's layout is created beneath it. |
| `-g, --global` | Use the user-level location (your home directory) instead of the project. |
| `--category NAME` | Category folder (Hermes). Defaults to the source sub-folder, else `imported`. |
| `--only a,b` / `--exclude a,b` | Select skills by name. |
| `--always-apply` | Rule agents: load the rule in every request instead of on demand. |
| `-f, --force` | Overwrite files that already exist. |
| `-n, --dry-run` | Print what would be written; change nothing. |
| `-y, --yes` | Skip the confirmation prompt. |
| `-v, --verbose` | List every file. |

`source` can be a folder, a single `SKILL.md`, a GitHub `user/repo` shorthand, or any git URL.

## Supported agents

| `--to` | Agent | Kind | Project location | User location (`--global`) |
| --- | --- | --- | --- | --- |
| `hermes` | Hermes Agent | skill folders | - | `~/.hermes/skills/<category>/<name>/` |
| `claude` | Claude Code / Claude Skills | skill folders | `.claude/skills/<name>/` | `~/.claude/skills/<name>/` |
| `codex` | OpenAI Codex | skill folders | `.agents/skills/<name>/` | `~/.codex/skills/<name>/` |
| `gemini` | Gemini CLI | skill folders | `.gemini/skills/<name>/` | `~/.gemini/skills/<name>/` |
| `opencode` | OpenCode | skill folders | `.opencode/skill/<name>/` | `~/.config/opencode/skill/<name>/` |
| `cursor` | Cursor | rules | `.cursor/rules/<name>.mdc` | - |
| `windsurf` | Windsurf | rules | `.windsurf/rules/<name>.md` | - |
| `copilot` | GitHub Copilot | rules | `.github/instructions/<name>.instructions.md` | - |
| `cline` | Cline / Roo Code | rules | `.clinerules/<name>.md` | `~/Documents/Cline/Rules/` |
| `aider` | Aider | rules | `.aider/conventions/<name>.md` | `~/.aider/conventions/` |
| `agents-md` | AGENTS.md (Codex, Amp, Jules, Zed ...) | single file | `AGENTS.md` | - |

> Agent loaders evolve quickly. The Hermes, Claude and Codex layouts follow their public docs;
> the OpenCode, Gemini CLI and rule-based locations are best-effort. If one is out of date,
> please [open an issue](../../issues/new?template=new_agent_adapter.md) - fixing an adapter is a ~10-line change.

## How it works

Most modern agents (Claude, Codex, Hermes, Gemini CLI, OpenCode) share the open
[Agent Skills](https://agentskills.io) format: a folder with a `SKILL.md` (YAML front matter +
Markdown) and optional `scripts/`, `references/`, `assets/`.

```text
 source ──► discover ──► normalise ──► adapter ──► files on disk
 (folder,     SKILL.md      Skill         one per      (or --dry-run
  repo, URL)  or rules      model         agent         preview)
```

1. **Discover** every `SKILL.md` (or rule file) in the source.
2. **Normalise** into an agent-neutral `Skill`: slugged `name`, single-line `description`
   (<= 1024 chars), body, front matter extras and bundled files.
3. **Adapt** to the target:
   - *Skill-folder agents* (Hermes, Claude, Codex, Gemini, OpenCode): write the folder in the
     right place with strict front matter. Hermes also gets a `version` and a category folder.
   - *Rule agents* (Cursor, Windsurf, Copilot, Cline, Aider): the skill becomes one rule file.
     The `description` becomes the activation hint (`description:` / `trigger: model_decision` / ...).
     Bundled files are copied to a sibling `skill-resources/` folder and every relative link in the
     body (`references/api.md`, `scripts/run.py`) is rewritten to the new path.
   - *AGENTS.md*: skills are merged between `<!-- skillshift:begin name -->` markers, so re-running
     updates them in place and never touches your hand-written content.
4. **Report** portability warnings so you can review anything agent-specific.

### What does not translate

Rule-based agents have no progressive disclosure or tool allow-lists, so `allowed-tools` is dropped
and long skills cost more context. Skills that call Claude-only tooling (`mcp__*`, `.claude/` paths)
are flagged, not rewritten - skillshift will never silently change what your instructions *say*.

## Development

```bash
git clone https://github.com/OWNER/skillshift && cd skillshift
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest          # run the tests
ruff check .    # lint
```

Adding a new agent is usually one small class - see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
