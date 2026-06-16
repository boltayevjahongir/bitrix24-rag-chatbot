"""Локальный демо-чат с ботом — без облака, без ключей, без Bitrix24.

Запуск:  python -m scripts.demo_cli
Показывает клиенту вживую: контекст, сбор данных, RAG-ответы, передачу менеджеру.
"""
from __future__ import annotations

import asyncio

from app.agent import Agent
from app.config import get_settings
from app.crm import build_crm
from app.llm import build_llm
from app.memory.storage import ConversationStore
from app.models import IncomingMessage

DIALOG_ID = "demo-dialog-1"


async def main() -> None:
    settings = get_settings()
    settings.db_path = "./data/demo.db"
    store = ConversationStore(settings.db_path)
    agent = Agent(settings, build_llm(settings), build_crm(settings), store)

    print("=" * 60)
    print("ДЕМО AI-бота Открытых линий Bitrix24")
    print(f"Режим: {'DEMO (mock)' if settings.is_demo else 'PROD'} | RAG: {agent.rag_backend}")
    print("Напишите сообщение (пустая строка — выход).")
    print("=" * 60)

    while True:
        try:
            text = input("\nКлиент> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            break
        reply = await agent.handle(IncomingMessage(dialog_id=DIALOG_ID, user_id="u1", text=text))
        print(f"\nБот> {reply.text}")
        collected = {k: v for k, v in reply.collected.model_dump().items() if v}
        if collected:
            print(f"  [собрано в карточку лида]: {collected}")
        if reply.handoff:
            print("  [диалог передан менеджеру]")
            break


if __name__ == "__main__":
    asyncio.run(main())
