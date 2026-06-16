"""Хранилище контекста переписки.

Бот обязан помнить, о чём говорил с пользователем (требование ТЗ).
Локально/в demo используется SQLite. В проде на Я.Облаке тот же интерфейс
легко заменяется на YDB (см. README → раздел «Хранилище»).

Хранит:
  - историю сообщений диалога (для контекста LLM);
  - уже собранные данные клиента (LeadData) — чтобы не спрашивать дважды;
  - служебное состояние (счётчик «непонятых» сообщений, флаг передачи менеджеру).
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from typing import Optional

from app.models import LeadData, Message, Role


class ConversationStore:
    def __init__(self, db_path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(db_path)) or ".", exist_ok=True)
        # check_same_thread=False + lock — FastAPI обслуживает запросы из разных потоков
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    dialog_id TEXT NOT NULL,
                    role      TEXT NOT NULL,
                    text      TEXT NOT NULL,
                    ts        DATETIME DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_messages_dialog ON messages(dialog_id);

                CREATE TABLE IF NOT EXISTS state (
                    dialog_id  TEXT PRIMARY KEY,
                    lead_json  TEXT NOT NULL DEFAULT '{}',
                    fails      INTEGER NOT NULL DEFAULT 0,
                    handed_off INTEGER NOT NULL DEFAULT 0
                );
                """
            )
            self._conn.commit()

    # --- сообщения -------------------------------------------------------
    def add_message(self, dialog_id: str, role: Role, text: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO messages(dialog_id, role, text) VALUES (?,?,?)",
                (dialog_id, role.value, text),
            )
            self._conn.commit()

    def history(self, dialog_id: str, limit: int = 20) -> list[Message]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT role, text FROM messages WHERE dialog_id=? ORDER BY id DESC LIMIT ?",
                (dialog_id, limit),
            ).fetchall()
        return [Message(role=Role(r), text=t) for r, t in reversed(rows)]

    # --- состояние / собранные данные -----------------------------------
    def _ensure_state(self, dialog_id: str) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO state(dialog_id) VALUES (?)", (dialog_id,)
        )

    def get_lead(self, dialog_id: str) -> LeadData:
        with self._lock:
            self._ensure_state(dialog_id)
            row = self._conn.execute(
                "SELECT lead_json FROM state WHERE dialog_id=?", (dialog_id,)
            ).fetchone()
        return LeadData(**json.loads(row[0])) if row else LeadData()

    def save_lead(self, dialog_id: str, lead: LeadData) -> None:
        with self._lock:
            self._ensure_state(dialog_id)
            self._conn.execute(
                "UPDATE state SET lead_json=? WHERE dialog_id=?",
                (json.dumps(lead.model_dump(), ensure_ascii=False), dialog_id),
            )
            self._conn.commit()

    def get_status(self, dialog_id: str) -> tuple[int, bool]:
        """Возвращает (fails, handed_off)."""
        with self._lock:
            self._ensure_state(dialog_id)
            row = self._conn.execute(
                "SELECT fails, handed_off FROM state WHERE dialog_id=?", (dialog_id,)
            ).fetchone()
        return (row[0], bool(row[1])) if row else (0, False)

    def set_fails(self, dialog_id: str, fails: int) -> None:
        with self._lock:
            self._ensure_state(dialog_id)
            self._conn.execute(
                "UPDATE state SET fails=? WHERE dialog_id=?", (fails, dialog_id)
            )
            self._conn.commit()

    def mark_handed_off(self, dialog_id: str) -> None:
        with self._lock:
            self._ensure_state(dialog_id)
            self._conn.execute(
                "UPDATE state SET handed_off=1 WHERE dialog_id=?", (dialog_id,)
            )
            self._conn.commit()

    # --- дообучение: экспорт переписок ----------------------------------
    def export_dialogs(self) -> list[dict]:
        """Выгрузка всех переписок — основа для дообучения (требование ТЗ)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT dialog_id, role, text, ts FROM messages ORDER BY dialog_id, id"
            ).fetchall()
        out: dict[str, list] = {}
        for dialog_id, role, text, ts in rows:
            out.setdefault(dialog_id, []).append({"role": role, "text": text, "ts": ts})
        return [{"dialog_id": d, "messages": m} for d, m in out.items()]
