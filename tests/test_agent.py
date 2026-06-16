"""Тесты ключевой логики: извлечение данных, отсутствие повторов, передача менеджеру."""
from __future__ import annotations

import asyncio
import os
import tempfile

from app.agent import Agent
from app.config import Settings
from app.crm.bitrix import MockBitrixClient
from app.dialog import qualification as q
from app.llm.mock import MockLLM
from app.memory.storage import ConversationStore
from app.models import IncomingMessage, LeadData


def _agent(tmp_db: str) -> tuple[Agent, MockBitrixClient]:
    settings = Settings(app_mode="demo", db_path=tmp_db, knowledge_base_dir="./knowledge_base")
    store = ConversationStore(tmp_db)
    crm = MockBitrixClient()
    return Agent(settings, MockLLM(), crm, store), crm


def test_extract_phone_and_product():
    lead = q.extract("Нужна инвалидная коляска, мой телефон +7 912 345-67-89", LeadData())
    assert lead.product_interest == "кресло-коляска"
    assert lead.phone == "+79123456789"


def test_extract_does_not_overwrite():
    current = LeadData(phone="+79990001122")
    lead = q.extract("звоните на 8 912 345 67 89", current)
    assert lead.phone == "+79990001122"  # уже собрано — не перезаписываем


def test_next_question_skips_collected():
    lead = LeadData(product_interest="ходунки")
    question = q.next_question(lead)
    assert "изделие вас интересует" not in question  # product уже собран


def test_context_is_remembered():
    with tempfile.TemporaryDirectory() as d:
        agent, _ = _agent(os.path.join(d, "t.db"))
        asyncio.run(agent.handle(IncomingMessage(dialog_id="x", user_id="u", text="нужна коляска")))
        asyncio.run(agent.handle(IncomingMessage(dialog_id="x", user_id="u", text="для мамы")))
        lead = agent._store.get_lead("x")
        assert lead.product_interest == "кресло-коляска"  # помнит из 1-го сообщения
        assert lead.patient == "близкому человеку"


def test_handoff_when_complete():
    with tempfile.TemporaryDirectory() as d:
        agent, crm = _agent(os.path.join(d, "t.db"))
        msg = "Меня зовут Иван, нужна коляска, телефон +7 912 345 67 89"
        reply = asyncio.run(agent.handle(IncomingMessage(dialog_id="y", user_id="u", text=msg)))
        assert reply.handoff is True
        assert crm.handed_off == ["y"]
        assert crm.leads  # данные записаны в карточку
