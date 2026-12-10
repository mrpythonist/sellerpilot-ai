"""AI agent workforce (Phase 4, v1.0 to v1.0.5).

LangGraph orchestrates the five workflow agents; the three
deterministic intelligence agents (inventory, profit, supplier) are
the Phase 3 intelligence modules, registered here so the eight
agent count is honest and so their work is visible through the same
registry, configuration, and execution history. No agent keeps its
own copy of business facts: every agent reads the shared business
context in app/agents/context.py, and every profit figure comes
from the deterministic profit module, never from a language model.
"""

from .registry import AGENT_REGISTRY, get_agent

__all__ = ["AGENT_REGISTRY", "get_agent"]
