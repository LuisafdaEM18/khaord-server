"""Ollama runtime and the agents that call it."""

from khaord.infrastructure.ollama.agents import AGENTS, Agent
from khaord.infrastructure.ollama.client import OllamaLanguageModel, language_model

__all__ = ["AGENTS", "Agent", "OllamaLanguageModel", "language_model"]
