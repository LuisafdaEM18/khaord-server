from collections.abc import Mapping, Sequence
from typing import Any, ClassVar

from khaord.application.model import ModelMessage
from khaord.application.ports import LanguageModel

AGENTS: dict[str, type["Agent"]] = {}


class Agent:
    """Base for every KHAORD agent.

    Subclasses live in this package, set `name`, and call `complete`.
    A subclass with a name is registered in `AGENTS` when the class is created.
    """

    name: ClassVar[str]

    def __init__(self, model: LanguageModel) -> None:
        self._model = model

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        name = cls.__dict__.get("name")
        if isinstance(name, str) and name:
            AGENTS[name] = cls

    def complete(
        self,
        messages: Sequence[ModelMessage],
        json_schema: Mapping[str, Any] | None = None,
    ) -> str:
        return self._model.complete(messages, json_schema=json_schema)
