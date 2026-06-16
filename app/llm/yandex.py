"""Клиент YandexGPT (Yandex Foundation Models, completion API).

Самая дешёвая модель по ТЗ — yandexgpt-lite. Стоимость считается по токенам,
поэтому system-промпт и история передаются компактно.

Док: https://yandex.cloud/ru/docs/foundation-models/operations/yandexgpt/create-prompt
"""
from __future__ import annotations

import httpx

from app.llm.base import LLMClient
from app.models import Message


class YandexGPT(LLMClient):
    def __init__(self, api_key: str, folder_id: str, model: str, api_url: str) -> None:
        self._api_key = api_key
        self._folder_id = folder_id
        self._model_uri = f"gpt://{folder_id}/{model}/latest"
        self._url = api_url

    async def complete(self, messages: list[Message], temperature: float = 0.3) -> str:
        payload = {
            "modelUri": self._model_uri,
            "completionOptions": {
                "stream": False,
                "temperature": temperature,
                "maxTokens": 1000,
            },
            "messages": [{"role": m.role.value, "text": m.text} for m in messages],
        }
        headers = {
            "Authorization": f"Api-Key {self._api_key}",
            "x-folder-id": self._folder_id,
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(self._url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        return data["result"]["alternatives"][0]["message"]["text"].strip()
