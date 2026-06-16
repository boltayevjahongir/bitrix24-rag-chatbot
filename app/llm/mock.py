"""Mock-LLM для DEMO-режима.

Работает без облака и без ключей — чтобы клиент мог запустить бота локально
и увидеть логику. Не «настоящий интеллект», но детерминированно демонстрирует:
  - ответ на вопрос на основе переданного RAG-контекста;
  - связный диалог с учётом истории.
В prod-режиме автоматически заменяется на YandexGPT (см. llm/__init__.py).
"""
from __future__ import annotations

from app.llm.base import LLMClient
from app.models import Message, Role


class MockLLM(LLMClient):
    async def complete(self, messages: list[Message], temperature: float = 0.3) -> str:
        system = next((m.text for m in messages if m.role == Role.system), "")
        user = next((m.text for m in reversed(messages) if m.role == Role.user), "")

        # Если оркестратор передал RAG-контекст — отвечаем на его основе.
        context = ""
        if "КОНТЕКСТ:" in system:
            context = system.split("КОНТЕКСТ:", 1)[1].strip()

        if context:
            snippet = context.split("\n")[0][:400]
            return (
                f"{snippet}\n\nПодскажите, пожалуйста, для кого подбираем изделие "
                f"и в каком вы городе — уточню детали и условия."
            )
        return (
            "Спасибо за обращение! Я помогу подобрать техническое средство "
            "реабилитации. Подскажите, пожалуйста, что именно вас интересует?"
        )
