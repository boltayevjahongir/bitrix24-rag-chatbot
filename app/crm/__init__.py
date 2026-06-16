"""Интеграция с Bitrix24: приём сообщений (imbot) и запись в карточку лида."""
from __future__ import annotations

from app.config import Settings
from app.crm.bitrix import BitrixClient, MockBitrixClient


def build_crm(settings: Settings):
    if settings.is_demo or not settings.bitrix_webhook_url:
        return MockBitrixClient()
    return BitrixClient(
        webhook_url=settings.bitrix_webhook_url,
        bot_id=settings.bitrix_bot_id,
        manager_id=settings.bitrix_manager_id,
    )
