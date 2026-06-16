"""LLM-абстракция: единый интерфейс для YandexGPT и mock (demo)."""
from __future__ import annotations

from app.config import Settings
from app.llm.base import LLMClient
from app.llm.mock import MockLLM
from app.llm.yandex import YandexGPT


def build_llm(settings: Settings) -> LLMClient:
    if settings.is_demo:
        return MockLLM()
    return YandexGPT(
        api_key=settings.yandex_api_key,
        folder_id=settings.yandex_folder_id,
        model=settings.yandex_model,
        api_url=settings.yandex_api_url,
    )
