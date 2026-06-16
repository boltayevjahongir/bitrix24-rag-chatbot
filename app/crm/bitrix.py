"""Клиент Bitrix24 REST.

Используется бюджетный путь из ТЗ: прямой REST через входящий вебхук,
без A2A и MCP Hub.

Методы, которые нужны боту Открытых линий:
  - imbot.message.add        — отправить сообщение пользователю;
  - imbot.chat.updateColor / imopenlines.bot.session.operator — передать менеджеру;
  - crm.lead.add / crm.lead.update — записать собранные данные в карточку лида.

Док: https://apidocs.bitrix24.ru/
"""
from __future__ import annotations

import httpx

from app.models import LeadData

# Сопоставление наших полей с полями карточки лида Bitrix24.
# UF_* — пользовательские поля, создаются в настройках CRM (см. README).
LEAD_FIELD_MAP = {
    "name": "TITLE",
    "phone": "PHONE",
    "city": "ADDRESS_CITY",
    "patient": "UF_CRM_PATIENT",
    "condition": "UF_CRM_CONDITION",
    "product_interest": "UF_CRM_PRODUCT",
    "has_ipra": "UF_CRM_IPRA",
}


class BitrixClient:
    def __init__(self, webhook_url: str, bot_id: str, manager_id: int) -> None:
        self._base = webhook_url.rstrip("/") + "/"
        self._bot_id = bot_id
        self._manager_id = manager_id

    async def _call(self, method: str, payload: dict) -> dict:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(self._base + method + ".json", json=payload)
            resp.raise_for_status()
            return resp.json()

    async def send_message(self, dialog_id: str, text: str) -> None:
        await self._call(
            "imbot.message.add",
            {"BOT_ID": self._bot_id, "DIALOG_ID": dialog_id, "MESSAGE": text},
        )

    async def handoff_to_manager(self, dialog_id: str) -> None:
        """Передать сессию Открытой линии живому оператору."""
        await self._call(
            "imopenlines.bot.session.operator", {"CHAT_ID": dialog_id}
        )

    def _lead_fields(self, lead: LeadData) -> dict:
        fields: dict = {}
        data = lead.model_dump()
        for our_key, bx_key in LEAD_FIELD_MAP.items():
            value = data.get(our_key)
            if value is None:
                continue
            if bx_key == "TITLE":
                fields[bx_key] = f"AI-бот: {value}"
            elif bx_key == "PHONE":
                fields[bx_key] = [{"VALUE": value, "VALUE_TYPE": "WORK"}]
            else:
                fields[bx_key] = value
        return fields

    async def upsert_lead(self, lead: LeadData, lead_id: int | None = None) -> int:
        """Создать или обновить карточку лида. Возвращает ID лида."""
        fields = self._lead_fields(lead)
        if lead_id:
            await self._call("crm.lead.update", {"id": lead_id, "fields": fields})
            return lead_id
        result = await self._call("crm.lead.add", {"fields": fields})
        return int(result["result"])


class MockBitrixClient:
    """Заглушка для DEMO: ничего не отправляет в облако, пишет в журнал."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.leads: list[dict] = []
        self.handed_off: list[str] = []

    async def send_message(self, dialog_id: str, text: str) -> None:
        self.sent.append((dialog_id, text))

    async def handoff_to_manager(self, dialog_id: str) -> None:
        self.handed_off.append(dialog_id)

    async def upsert_lead(self, lead: LeadData, lead_id: int | None = None) -> int:
        new_id = lead_id or (len(self.leads) + 1000)
        self.leads.append({"id": new_id, **lead.model_dump()})
        return new_id
