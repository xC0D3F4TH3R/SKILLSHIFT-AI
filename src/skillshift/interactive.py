"""Tiny dependency-free prompts for the interactive wizard."""

from __future__ import annotations

import sys
from typing import Callable, List, Optional, Sequence

InputFn = Callable[[str], str]


def ask(prompt: str, default: Optional[str] = None, input_fn: Optional[InputFn] = None) -> str:
    suffix = f" [{default}]" if default else ""
    answer = (input_fn or input)(f"{prompt}{suffix}: ").strip()
    return answer or (default or "")


def confirm(prompt: str, default: bool = True, input_fn: Optional[InputFn] = None) -> bool:
    hint = "Y/n" if default else "y/N"
    answer = (input_fn or input)(f"{prompt} [{hint}]: ").strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes")


def choose(
    prompt: str,
    options: Sequence[str],
    default: int = 1,
    input_fn: Optional[InputFn] = None,
    out=None,
) -> int:
    """Numbered menu. Returns the zero-based index of the chosen option."""
    out = out or sys.stdout
    print(prompt, file=out)
    for i, label in enumerate(options, 1):
        print(f"  {i:>2}) {label}", file=out)
    while True:
        raw = (input_fn or input)(f"Choose 1-{len(options)} [{default}]: ").strip()
        if not raw:
            return default - 1
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print("  Please enter one of the numbers above.", file=out)


def multi_names(names: List[str]) -> str:
    return (
        ", ".join(names) if len(names) <= 8 else ", ".join(names[:8]) + f", ... (+{len(names) - 8})"
    )
