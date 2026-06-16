"""FastAPI-приложение: вебхук Открытых линий Bitrix24 + сервисные эндпоинты.

Bitrix24 шлёт события бота (ONIMBOTMESSAGEADD) POST-запросом на /bitrix/webhook.
Мы их нормализуем и отдаём в Agent. Ответ бот отправляет сам через REST
(imbot.message.add), поэтому HTTP-ответ вебхуку — просто 200 OK.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from app.agent import Agent
from app.config import get_settings
from app.crm import build_crm
from app.llm import build_llm
from app.memory.storage import ConversationStore
from app.models import BotReply, IncomingMessage

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    store = ConversationStore(settings.db_path)
    llm = build_llm(settings)
    crm = build_crm(settings)
    app.state.agent = Agent(settings, llm, crm, store)
    app.state.store = store
    yield


app = FastAPI(title="AI-бот Открытых линий Bitrix24", version="1.0.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "mode": "demo" if settings.is_demo else "prod",
        "rag_backend": app.state.agent.rag_backend,
    }


def _parse_bitrix_event(form: dict) -> IncomingMessage | None:
    """Разбор формата событий Bitrix (data[PARAMS][...]).

    Bitrix присылает application/x-www-form-urlencoded с вложенными ключами.
    Поддержан и упрощённый JSON (для тестов/собственного REST-хука)."""
    event = form.get("event") or form.get("data[BOT][BOT_CODE]")
    # упрощённый формат
    if "dialog_id" in form and "text" in form:
        return IncomingMessage(
            dialog_id=str(form["dialog_id"]),
            user_id=str(form.get("user_id", form["dialog_id"])),
            text=str(form["text"]),
        )
    # формат Bitrix
    text = form.get("data[PARAMS][MESSAGE]")
    dialog_id = form.get("data[PARAMS][DIALOG_ID]")
    user_id = form.get("data[PARAMS][FROM_USER_ID]")
    if text and dialog_id:
        return IncomingMessage(dialog_id=str(dialog_id), user_id=str(user_id or dialog_id), text=str(text))
    return None


@app.post("/bitrix/webhook")
async def bitrix_webhook(request: Request) -> dict:
    ctype = request.headers.get("content-type", "")
    if "application/json" in ctype:
        form = await request.json()
    else:
        form = dict((await request.form()))

    incoming = _parse_bitrix_event(form)
    if incoming is None:
        return {"status": "ignored"}

    reply: BotReply = await request.app.state.agent.handle(incoming)
    return {"status": "ok", "handoff": reply.handoff}


@app.get("/admin/export")
async def export_dialogs() -> dict:
    """Выгрузка переписок для дообучения (требование ТЗ)."""
    return {"dialogs": app.state.store.export_dialogs()}
