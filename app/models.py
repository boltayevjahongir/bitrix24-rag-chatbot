"""Pydantic-схемы домена."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Role(str, Enum):
    user = "user"
    assistant = "assistant"
    system = "system"


class Message(BaseModel):
    role: Role
    text: str


class LeadData(BaseModel):
    """Данные, которые бот собирает и пишет в карточку лида Bitrix24.

    Поля соответствуют сценарию квалификации клиента (подбор ТСР).
    None = ещё не собрано.
    """

    name: Optional[str] = None
    phone: Optional[str] = None
    city: Optional[str] = None
    # Для кого подбираем ТСР (сам / родственник)
    patient: Optional[str] = None
    # Диагноз / ограничение мобильности
    condition: Optional[str] = None
    # Какое изделие интересует (кресло-коляска, ходунки, ...)
    product_interest: Optional[str] = None
    # Есть ли ИПРА / возможность компенсации ФСС
    has_ipra: Optional[str] = None

    def missing_fields(self) -> list[str]:
        return [k for k, v in self.model_dump().items() if v is None]

    def is_complete(self) -> bool:
        # Минимально достаточный набор для передачи менеджеру
        required = ["name", "phone", "product_interest"]
        return all(getattr(self, f) for f in required)


class IncomingMessage(BaseModel):
    """Нормализованное входящее сообщение (после парсинга вебхука Bitrix)."""

    dialog_id: str = Field(..., description="ID диалога/чата Открытой линии")
    user_id: str
    text: str


class BotReply(BaseModel):
    dialog_id: str
    text: str
    handoff: bool = False  # передать диалог менеджеру
    collected: LeadData = LeadData()
