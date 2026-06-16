"""Базовый интерфейс LLM-клиента."""
from __future__ import annotations

from abc import ABC, abstractmethod

from app.models import Message


class LLMClient(ABC):
    @abstractmethod
    async def complete(self, messages: list[Message], temperature: float = 0.3) -> str:
        """Сгенерировать ответ по списку сообщений (system + история + текущий запрос)."""
        raise NotImplementedError
