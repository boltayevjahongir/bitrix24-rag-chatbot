"""Конфигурация приложения. Читается из переменных окружения / .env."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Режим
    app_mode: str = "demo"  # demo | prod

    # YandexGPT
    yandex_api_key: str = ""
    yandex_folder_id: str = ""
    yandex_model: str = "yandexgpt-lite"
    yandex_api_url: str = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"

    # Bitrix24
    bitrix_webhook_url: str = ""
    bitrix_bot_id: str = ""
    bitrix_manager_id: int = 1

    # Хранилище
    db_path: str = "./data/conversations.db"

    # RAG
    knowledge_base_dir: str = "./knowledge_base"
    rag_min_score: float = 0.25
    rag_top_k: int = 4

    # Переадресация
    handoff_after_fails: int = 2

    @property
    def is_demo(self) -> bool:
        return self.app_mode.lower() == "demo" or not self.yandex_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
