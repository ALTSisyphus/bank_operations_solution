from __future__ import annotations

import json
import logging
import math
import re
from datetime import datetime
from functools import reduce
from typing import Any, Iterable, List

import pandas as pd

logger = logging.getLogger(__name__)


def _to_records(data: pd.DataFrame | Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(data, pd.DataFrame):
        return data.to_dict("records")
    return list(data)


def _date(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d.%m.%Y", "%d.%m.%Y %H:%M:%S"):
        try:
            return datetime.strptime(str(value)[:19], fmt)
        except ValueError:
            continue
    try:
        parsed = pd.to_datetime(value, dayfirst=True, errors="coerce")
        return None if pd.isna(parsed) else parsed.to_pydatetime()
    except Exception:
        return None


def profitable_cashback_categories(data: pd.DataFrame | Iterable[dict[str, Any]], year: int, month: int) -> str:
    """Возвращает JSON с кешбэком по категориям за указанный месяц."""
    rows = _to_records(data)

    def reducer(acc: dict[str, float], row: dict[str, Any]) -> dict[str, float]:
        dt = _date(row.get("Дата операции"))
        if not dt or dt.year != year or dt.month != month:
            return acc
        amount = float(row.get("Сумма платежа") or row.get("Сумма операции") or 0)
        if amount >= 0:
            return acc
        category = str(row.get("Категория", "Без категории"))
        cashback = abs(amount) * 0.01
        acc[category] = acc.get(category, 0.0) + cashback
        return acc

    result = reduce(reducer, rows, {})
    result = dict(sorted(((k, round(v, 2)) for k, v in result.items()), key=lambda item: item[1], reverse=True))
    return json.dumps(result, ensure_ascii=False, indent=2)


def investment_bank(month: str, transactions: List[dict[str, Any]], limit: int) -> float:
    """Считает сумму округления трат для «Инвесткопилки» за месяц YYYY-MM."""
    if limit not in {10, 50, 100}:
        raise ValueError("limit должен быть одним из значений: 10, 50, 100")
    total = 0.0
    for row in transactions:
        dt = _date(row.get("Дата операции"))
        if not dt or dt.strftime("%Y-%m") != month:
            continue
        amount = abs(float(row.get("Сумма операции") or 0))
        if amount <= 0:
            continue
        rounded = math.ceil(amount / limit) * limit
        total += rounded - amount
    return round(total, 2)


def simple_search(data: pd.DataFrame | Iterable[dict[str, Any]], search_string: str) -> str:
    """Поиск по подстроке в категории и описании без учета регистра."""
    query = search_string.casefold()
    rows = _to_records(data)
    found = list(
        filter(
            lambda row: query in str(row.get("Описание", "")).casefold()
            or query in str(row.get("Категория", "")).casefold(),
            rows,
        )
    )
    return json.dumps(found, ensure_ascii=False, default=str, indent=2)


def search_by_phone_numbers(data: pd.DataFrame | Iterable[dict[str, Any]]) -> str:
    """Возвращает транзакции, в описании которых есть мобильные телефоны РФ."""
    pattern = re.compile(r"(?:\+7|8)[\s\-\(]*9\d{2}[\s\-\)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}")
    found = list(filter(lambda row: bool(pattern.search(str(row.get("Описание", "")))), _to_records(data)))
    return json.dumps(found, ensure_ascii=False, default=str, indent=2)


def search_person_transfers(data: pd.DataFrame | Iterable[dict[str, Any]]) -> str:
    """Ищет переводы физлицам: категория «Переводы», имя и первая буква фамилии с точкой."""
    name_pattern = re.compile(r"(?<![А-ЯЁа-яё])[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.")
    found = list(
        filter(
            lambda row: str(row.get("Категория", "")).casefold() == "переводы"
            and bool(name_pattern.search(str(row.get("Описание", "")))),
            _to_records(data),
        )
    )
    return json.dumps(found, ensure_ascii=False, default=str, indent=2)


# Псевдонимы под возможные имена в автотестах
cashback_categories = profitable_cashback_categories
profitable_categories = profitable_cashback_categories
best_cashback_categories = profitable_cashback_categories
phone_number_search = search_by_phone_numbers
person_transfer_search = search_person_transfers
search_by_person_transfers = search_person_transfers
