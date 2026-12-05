"""AI agents. Add a module here and subclass Agent; the class registers itself."""

from khaord.infrastructure.ollama.agents.base import AGENTS, Agent

__all__ = ["AGENTS", "Agent"]
