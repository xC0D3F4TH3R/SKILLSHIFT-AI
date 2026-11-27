"""Registry of supported target agents."""

from __future__ import annotations

from typing import Dict, List

from .aggregate import AgentsMdAdapter
from .base import Adapter, Artifact, Context
from .native import (
    ClaudeAdapter,
    CodexAdapter,
    GeminiAdapter,
    HermesAdapter,
    OpenCodeAdapter,
)
from .rules import (
    AiderAdapter,
    ClineAdapter,
    CopilotAdapter,
    CursorAdapter,
    WindsurfAdapter,
)

_ADAPTERS: List[Adapter] = [
    HermesAdapter(),
    ClaudeAdapter(),
    CodexAdapter(),
    GeminiAdapter(),
    OpenCodeAdapter(),
    CursorAdapter(),
    WindsurfAdapter(),
    CopilotAdapter(),
    ClineAdapter(),
    AiderAdapter(),
    AgentsMdAdapter(),
]


def all_adapters() -> List[Adapter]:
    return list(_ADAPTERS)


def _index() -> Dict[str, Adapter]:
    index: Dict[str, Adapter] = {}
    for adapter in _ADAPTERS:
        index[adapter.id] = adapter
        for alias in adapter.aliases:
            index[alias] = adapter
    return index


def get_adapter(name: str) -> Adapter:
    key = name.strip().lower().replace("_", "-")
    try:
        return _index()[key]
    except KeyError:
        known = ", ".join(a.id for a in _ADAPTERS)
        raise KeyError(f"Unknown agent {name!r}. Choose one of: {known}") from None


__all__ = ["Adapter", "Artifact", "Context", "all_adapters", "get_adapter"]
