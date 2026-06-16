"""Оркестратор бота: связывает память, RAG, LLM, сбор данных и CRM.

Конвейер обработки одного входящего сообщения:
  1. сохранить сообщение в историю (контекст);
  2. извлечь данные клиента из текста и обновить карточку (не спрашивая дважды);
  3. найти релевантный контекст в базе знаний (RAG);
  4. сгенерировать ответ LLM с учётом истории и контекста;
  5. добавить уточняющий вопрос по недостающим данным;
  6. записать собранные данные в карточку лида Bitrix24;
  7. при необходимости — передать диалог менеджеру.
"""
from __future__ import annotations

from app.config import Settings
from app.dialog import qualification as q
from app.llm.base import LLMClient
from app.memory.storage import ConversationStore
from app.models import BotReply, IncomingMessage, LeadData, Message, Role
from app.rag.loader import load_chunks
from app.rag.store import VectorStore

SYSTEM_PROMPT = (
    "Ты — вежливый ассистент компании по продаже технических средств реабилитации (ТСР). "
    "Отвечай кратко, по-русски, только на основе предоставленного контекста. "
    "Если информации недостаточно — честно скажи и предложи помощь менеджера. "
    "Не выдумывай цены и характеристики."
)


class Agent:
    def __init__(self, settings: Settings, llm: LLMClient, crm, store: ConversationStore) -> None:
        self._settings = settings
        self._llm = llm
        self._crm = crm
        self._store = store
        self._rag = VectorStore()
        self._rag.index(load_chunks(settings.knowledge_base_dir))

    @property
    def rag_backend(self) -> str:
        return self._rag.backend

    def _retrieve(self, query: str) -> str:
        hits = self._rag.search(query, top_k=self._settings.rag_top_k)
        good = [(c, s) for c, s in hits if s >= self._settings.rag_min_score]
        if not good:
            return ""
        return "\n\n".join(c.text for c, _ in good)

    def _build_messages(self, dialog_id: str, context: str) -> list[Message]:
        system = SYSTEM_PROMPT
        if context:
            system += f"\n\nКОНТЕКСТ:\n{context}"
        msgs = [Message(role=Role.system, text=system)]
        msgs.extend(self._store.history(dialog_id, limit=12))
        return msgs

    async def handle(self, incoming: IncomingMessage) -> BotReply:
        dialog_id = incoming.dialog_id
        text = incoming.text

        # Если диалог уже передан менеджеру — бот молчит.
        _, handed_off = self._store.get_status(dialog_id)
        if handed_off:
            return BotReply(dialog_id=dialog_id, text="", handoff=True)

        # 1. контекст
        self._store.add_message(dialog_id, Role.user, text)

        # 2. сбор данных
        lead = self._store.get_lead(dialog_id)
        history = self._store.history(dialog_id, limit=4)
        asked_name = any(
            m.role == Role.assistant and "обращаться" in m.text for m in history
        )
        before = lead.model_dump()
        lead = q.extract(text, lead)
        lead = q.extract_name_if_asked(text, asked_name, lead)
        learned_something = lead.model_dump() != before
        self._store.save_lead(dialog_id, lead)

        # 3. RAG
        context = self._retrieve(text)

        # 4. ответ LLM
        messages = self._build_messages(dialog_id, context)
        answer = await self._llm.complete(messages)

        # 5. уточняющий вопрос по недостающим данным
        fails, _ = self._store.get_status(dialog_id)
        # «Непонятым» считаем сообщение, из которого бот не извлёк данных
        # И не нашёл релевантного ответа в базе знаний.
        if not context and not learned_something:
            fails += 1
            self._store.set_fails(dialog_id, fails)
        else:
            self._store.set_fails(dialog_id, 0)
            fails = 0

        question = q.next_question(lead)
        if question and question.split("?")[0][:20] not in answer:
            answer = f"{answer}\n\n{question}"

        # 6. запись в карточку лида (только если есть что писать)
        if any(lead.model_dump().values()):
            await self._crm.upsert_lead(lead)

        # 7. переадресация менеджеру
        handoff = lead.is_complete() or fails >= self._settings.handoff_after_fails
        if handoff:
            answer = (
                "Спасибо! Я передаю ваш запрос менеджеру — он свяжется с вами "
                "в ближайшее время и поможет с подбором и оформлением."
            )
            self._store.mark_handed_off(dialog_id)
            await self._crm.handoff_to_manager(dialog_id)

        self._store.add_message(dialog_id, Role.assistant, answer)
        await self._crm.send_message(dialog_id, answer)

        return BotReply(dialog_id=dialog_id, text=answer, handoff=handoff, collected=lead)
