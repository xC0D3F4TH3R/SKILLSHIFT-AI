"""Command line interface: ``skillshift``."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, List, Optional

from . import __version__
from .adapters import Adapter, Context, all_adapters, get_adapter
from .convert import Report, convert_skills
from .discovery import DiscoveryError, discover
from .interactive import ask, choose, confirm, multi_names
from .model import Skill

_GITHUB_SHORTHAND = re.compile(r"^[\w.\-]+/[\w.\-]+$")


# --------------------------------------------------------------------------- #
# Output helpers
# --------------------------------------------------------------------------- #


def _color_enabled() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def _c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _color_enabled() else text


def _ok(msg: str) -> str:
    return _c("✔", "32") + " " + msg


def _warn(msg: str) -> str:
    return _c("!", "33") + " " + msg


def _err(msg: str) -> None:
    print(_c("error:", "31") + " " + msg, file=sys.stderr)


# --------------------------------------------------------------------------- #
# Source resolution (local path or git repository)
# --------------------------------------------------------------------------- #


def _looks_like_git(source: str) -> bool:
    return source.startswith(
        ("http://", "https://", "git@", "ssh://", "file://")
    ) or source.endswith(".git")


@contextmanager
def resolve_source(source: str) -> Iterator[Path]:
    """Yield a local directory for ``source`` (cloning git URLs when needed)."""
    path = Path(source).expanduser()
    if path.exists():
        yield path
        return

    url: Optional[str] = None
    if _looks_like_git(source):
        url = source
    elif _GITHUB_SHORTHAND.match(source):
        url = f"https://github.com/{source}.git"
    if url is None:
        raise DiscoveryError(f"Path does not exist: {source}")
    if shutil.which("git") is None:
        raise DiscoveryError("git is required to fetch remote repositories but was not found")

    tmp = Path(tempfile.mkdtemp(prefix="skillshift-"))
    try:
        print(f"Cloning {url} ...")
        proc = subprocess.run(
            ["git", "clone", "--depth", "1", "--quiet", url, str(tmp / "repo")],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise DiscoveryError(f"git clone failed: {proc.stderr.strip() or proc.stdout.strip()}")
        yield tmp / "repo"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# --------------------------------------------------------------------------- #
# Core command implementations
# --------------------------------------------------------------------------- #


@dataclass
class ConvertOptions:
    source: str
    target: Optional[str] = None
    out: Optional[str] = None
    user_scope: bool = False
    category: Optional[str] = None
    only: Optional[List[str]] = None
    exclude: Optional[List[str]] = None
    force: bool = False
    dry_run: bool = False
    yes: bool = False
    always_apply: bool = False
    verbose: bool = False


def _filter(
    skills: List[Skill], only: Optional[List[str]], exclude: Optional[List[str]]
) -> List[Skill]:
    def matches(skill: Skill, names: List[str]) -> bool:
        keys = {skill.name}
        if skill.root is not None:
            keys.add(skill.root.name)
        return bool(keys & set(names))

    if only:
        skills = [s for s in skills if matches(s, only)]
    if exclude:
        skills = [s for s in skills if not matches(s, exclude)]
    return skills


def _resolve_scope(adapter: Adapter, opts: ConvertOptions) -> Context:
    cwd = Path.cwd()
    if opts.out:
        scope, root = "custom", Path(opts.out).expanduser().resolve()
    elif opts.user_scope:
        scope, root = "user", Path.home()
    else:
        scope = adapter.default_scope
        root = Path.home() if scope == "user" else cwd
    if not adapter.supports(scope):
        raise ValueError(
            f"{adapter.label} has no {scope}-level skills location. "
            f"Try {'--out DIR' if scope == 'user' else '--global'} instead."
        )
    return Context(
        root=root, cwd=cwd, scope=scope, category=opts.category, always_apply=opts.always_apply
    )


def _print_report(report: Report, adapter: Adapter, ctx: Context, verbose: bool) -> None:
    verb = "Would convert" if report.dry_run else "Converted"
    where = adapter.base_dir(ctx)
    print()
    print(_ok(f"{verb} {len(report.skills)} skill(s) for {adapter.label}"))
    print(f"  destination: {where}")

    def is_primary(r) -> bool:
        return r.path.name in ("SKILL.md", "AGENTS.md") or r.path.parent == where

    shown = (
        report.results
        if (verbose or report.dry_run)
        else [r for r in report.results if is_primary(r)]
    )
    for r in shown:
        mark = {"written": "+", "overwritten": "~", "unchanged": "=", "skipped": "-"}[r.status]
        print(f"  {mark} {r.path}  ({r.status})")
    print(
        f"  files: {report.count('written')} written, {report.count('overwritten')} overwritten, "
        f"{report.count('unchanged')} unchanged, {report.count('skipped')} skipped"
    )
    if report.count("skipped"):
        print(_warn("some files already exist and were skipped - re-run with --force to overwrite"))
    if report.warnings:
        print()
        print(_c("Review these:", "33"))
        for w in report.warnings:
            print(f"  {_warn(w)}")
    if adapter.notes:
        print()
        for note in adapter.notes:
            print(f"  note: {note}")


def run_convert(opts: ConvertOptions, interactive: bool = False) -> int:
    try:
        with resolve_source(opts.source) as src:
            skills = discover(src)
            skills = _filter(skills, opts.only, opts.exclude)
            if not skills:
                _err("no skills found (looked for SKILL.md folders and known rule files)")
                return 1

            print(f"Found {len(skills)} skill(s): {multi_names([s.name for s in skills])}")

            if opts.target is None:
                if not interactive:
                    _err("missing --to <agent>. Run `skillshift agents` to see the options.")
                    return 2
                opts.target = _prompt_target()

            adapter = get_adapter(opts.target)
            if (
                interactive
                and not opts.out
                and not opts.user_scope
                and adapter.project_subpath is not None
                and adapter.user_subpath is not None
            ):
                idx = choose(
                    "Where should the skills be installed?",
                    [
                        f"this project   ({Path.cwd() / adapter.project_subpath})",
                        f"globally       ({Path.home() / adapter.user_subpath})",
                        "a custom directory",
                    ],
                )
                if idx == 1:
                    opts.user_scope = True
                elif idx == 2:
                    opts.out = ask("Output root directory", default=str(Path.cwd()))
            ctx = _resolve_scope(adapter, opts)

            if interactive and not opts.yes:
                if not confirm(
                    f"Convert {len(skills)} skill(s) to {adapter.label} in {adapter.base_dir(ctx)}?"
                ):
                    print("Aborted.")
                    return 1

            report = convert_skills(skills, adapter, ctx, force=opts.force, dry_run=opts.dry_run)
            _print_report(report, adapter, ctx, opts.verbose)
            return 0
    except (DiscoveryError, KeyError, ValueError) as exc:
        _err(str(exc.args[0]) if isinstance(exc, KeyError) else str(exc))
        return 1


def _prompt_target() -> str:
    adapters = all_adapters()
    labels = [f"{a.label:<42} {a.blurb}" for a in adapters]
    idx = choose("Which agent do you want to convert the skills for?", labels)
    return adapters[idx].id


def cmd_agents(_args: argparse.Namespace) -> int:
    print("Supported target agents:\n")
    for a in all_adapters():
        print(f"  {a.id:<10} {a.label}")
        print(f"  {'':<10} {a.blurb}  [{a.kind}]")
    print("\nUse: skillshift convert <source> --to <id>")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    try:
        with resolve_source(args.source) as src:
            skills = discover(src)
    except DiscoveryError as exc:
        _err(str(exc))
        return 1
    if not skills:
        _err("no skills found")
        return 1
    for s in skills:
        res = f", {len(s.resources)} bundled file(s)" if s.resources else ""
        print(f"{s.name}  [{s.origin}{res}]")
        print(f"    {s.description}")
        for w in s.warnings:
            print(f"    {_warn(w)}")
    print(f"\n{len(skills)} skill(s) found.")
    return 0


def cmd_convert(args: argparse.Namespace) -> int:
    opts = ConvertOptions(
        source=args.source,
        target=args.to,
        out=args.out,
        user_scope=args.global_scope,
        category=args.category,
        only=_split(args.only),
        exclude=_split(args.exclude),
        force=args.force,
        dry_run=args.dry_run,
        yes=True if args.yes or not sys.stdin.isatty() else False,
        always_apply=args.always_apply,
        verbose=args.verbose,
    )
    return run_convert(opts, interactive=args.to is None and sys.stdin.isatty())


def _split(value: Optional[str]) -> Optional[List[str]]:
    return [v.strip() for v in value.split(",") if v.strip()] if value else None


def cmd_wizard() -> int:
    print(_c("skillshift", "1") + f" {__version__} - convert AI agent skills between agents\n")
    source = ask("Skills source (folder, SKILL.md, GitHub 'user/repo' or git URL)", default=".")
    opts = ConvertOptions(source=source)
    return run_convert(opts, interactive=True)


# --------------------------------------------------------------------------- #
# Argument parsing
# --------------------------------------------------------------------------- #


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skillshift",
        description="Convert AI agent skills (Claude, Codex, Hermes, Cursor, ...) between agents.",
    )
    parser.add_argument("--version", action="version", version=f"skillshift {__version__}")
    sub = parser.add_subparsers(dest="command")

    c = sub.add_parser("convert", help="convert skills to another agent's format")
    c.add_argument("source", help="folder, SKILL.md file, GitHub 'user/repo' or git URL")
    c.add_argument("-t", "--to", metavar="AGENT", help="target agent (see `skillshift agents`)")
    c.add_argument("-o", "--out", metavar="DIR", help="root directory to write into")
    c.add_argument(
        "-g",
        "--global",
        dest="global_scope",
        action="store_true",
        help="install into the user-level (home) location instead of the project",
    )
    c.add_argument("--category", help="category folder (Hermes)")
    c.add_argument("--only", metavar="NAMES", help="comma-separated skill names to include")
    c.add_argument("--exclude", metavar="NAMES", help="comma-separated skill names to skip")
    c.add_argument(
        "--always-apply",
        action="store_true",
        help="rule-based agents: load the rule in every request",
    )
    c.add_argument("-f", "--force", action="store_true", help="overwrite existing files")
    c.add_argument(
        "-n", "--dry-run", action="store_true", help="show what would happen, write nothing"
    )
    c.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")
    c.add_argument("-v", "--verbose", action="store_true", help="list every file")
    c.set_defaults(func=cmd_convert)

    i = sub.add_parser("inspect", help="list the skills found in a source")
    i.add_argument("source")
    i.set_defaults(func=cmd_inspect)

    a = sub.add_parser("agents", help="list supported target agents")
    a.set_defaults(func=cmd_agents)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        if sys.stdin.isatty():
            try:
                return cmd_wizard()
            except (KeyboardInterrupt, EOFError):
                print("\nAborted.")
                return 130
        parser.print_help()
        return 0
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nAborted.")
        return 130
    except BrokenPipeError:  # e.g. `skillshift ... | head`
        sys.stderr.close()
        return 0


if __name__ == "__main__":
    sys.exit(main())
