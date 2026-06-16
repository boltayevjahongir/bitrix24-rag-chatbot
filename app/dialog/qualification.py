"""Логика сбора данных и квалификации клиента (сценарий подбора ТСР).

Реализует требования ТЗ:
  - анализ сообщения на наличие нужной информации (извлечение);
  - заполнение карточки только корректными данными;
  - уточняющие вопросы для недостающих полей;
  - не задавать один и тот же вопрос дважды (учёт уже собранного).

Извлечение сделано детерминированными правилами (regex + словари): это
надёжно для контактов (телефон/город) и работает в demo без LLM. В проде
эти же поля дополнительно подтверждаются ответом YandexGPT (см. agent.py).
"""
from __future__ import annotations

import re

from app.models import LeadData

PHONE_RE = re.compile(r"(?:\+7|8|7)?[\s\-(]*\d{3}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}")
NAME_RE = re.compile(r"(?:меня зовут|зовут меня|меня звать)\s+([А-ЯЁ][а-яё]+)", re.IGNORECASE)

# Сопоставление: основа (учитывает падежи: «в Казани», «из Москвы») -> канон.
CITY_STEMS = {
    "москв": "Москва", "санкт-петербург": "Санкт-Петербург", "спб": "Санкт-Петербург",
    "питер": "Санкт-Петербург", "новосибирск": "Новосибирск", "екатеринбург": "Екатеринбург",
    "казан": "Казань", "нижн": "Нижний Новгород", "челябинск": "Челябинск",
    "самар": "Самара", "омск": "Омск", "ростов": "Ростов", "уф": "Уфа",
    "красноярск": "Красноярск", "воронеж": "Воронеж", "перм": "Пермь",
    "волгоград": "Волгоград", "краснодар": "Краснодар",
}

PRODUCTS = {
    "кресло-коляска": ["коляск", "кресло-коляск", "инвалидн", "кресло"],
    "ходунки": ["ходунк", "роллатор", "опор", "трост"],
    "противопролежневый матрас": ["матрас", "пролежн"],
}

# Порядок и формулировки уточняющих вопросов.
# Каждый вопрос задаётся только если поле ещё не собрано.
QUESTION_ORDER = [
    ("product_interest", "Какое изделие вас интересует — например, кресло-коляска, ходунки или противопролежневый матрас?"),
    ("patient", "Подскажите, изделие подбираем для вас или для близкого человека?"),
    ("condition", "Опишите, пожалуйста, ситуацию: какое ограничение мобильности или диагноз?"),
    ("city", "В каком вы городе? Это нужно для расчёта доставки."),
    ("has_ipra", "Есть ли у вас ИПРА (программа реабилитации)? Тогда возможна компенсация через ФСС."),
    ("name", "Как я могу к вам обращаться?"),
    ("phone", "Оставьте, пожалуйста, контактный телефон — менеджер свяжется и подтвердит заказ."),
]


def _normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11 and digits[0] in "78":
        digits = "7" + digits[1:]
    return "+" + digits if digits else raw


def extract(text: str, current: LeadData) -> LeadData:
    """Достаёт из сообщения новые данные. Уже заполненные поля не перезаписывает."""
    updated = current.model_copy()
    low = text.lower()

    if not updated.phone:
        m = PHONE_RE.search(text)
        if m and len(re.sub(r"\D", "", m.group())) >= 10:
            updated.phone = _normalize_phone(m.group())

    if not updated.city:
        for stem, canon in CITY_STEMS.items():
            if stem in low:
                updated.city = canon
                break

    if not updated.product_interest:
        for product, keys in PRODUCTS.items():
            if any(k in low for k in keys):
                updated.product_interest = product
                break

    if not updated.patient:
        if any(w in low for w in ["для себя", "мне ", "себе", "у меня"]):
            updated.patient = "себе"
        elif any(w in low for w in ["мам", "пап", "бабушк", "дедушк", "родств", "близк", "для нег", "для не"]):
            updated.patient = "близкому человеку"

    if not updated.name:
        m = NAME_RE.search(text)
        if m:
            updated.name = m.group(1).title()

    if not updated.has_ipra:
        if "ипра" in low or "фсс" in low or "компенсац" in low:
            updated.has_ipra = "да" if ("есть" in low or "да" in low) else "уточняется"

    return updated


def next_question(lead: LeadData) -> str | None:
    """Следующий уместный уточняющий вопрос (пропускает уже собранное)."""
    for field, question in QUESTION_ORDER:
        if not getattr(lead, field):
            return question
    return None


def extract_name_if_asked(text: str, asked_name: bool, current: LeadData) -> LeadData:
    """Имя извлекаем только если мы его спрашивали (избегаем ложных срабатываний)."""
    if asked_name and not current.name:
        candidate = text.strip().split("\n")[0]
        if 1 <= len(candidate.split()) <= 3 and candidate.replace(" ", "").isalpha():
            updated = current.model_copy()
            updated.name = candidate.title()
            return updated
    return current
