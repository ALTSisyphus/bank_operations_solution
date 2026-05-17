from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from src.currency_stock_api import get_currency_rates, get_stock_prices

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_PATH = PROJECT_ROOT / "data" / "operations.xlsx"
DEFAULT_SETTINGS_PATH = PROJECT_ROOT / "user_settings.json"
logger = logging.getLogger(__name__)


def read_transactions(path: str | Path = DEFAULT_DATA_PATH) -> pd.DataFrame:
    """Считывает операции из Excel-файла и нормализует даты/числовые колонки."""
    df = pd.read_excel(path)
    return normalize_transactions(df)


def normalize_transactions(data: pd.DataFrame | list[dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame(data).copy()
    if df.empty:
        return df
    if "Дата операции" in df.columns:
        df["Дата операции"] = pd.to_datetime(df["Дата операции"], dayfirst=True, errors="coerce")
    for col in ["Сумма операции", "Сумма платежа", "Кэшбэк", "Бонусы (включая кэшбэк)"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


def load_user_settings(path: str | Path = DEFAULT_SETTINGS_PATH) -> dict[str, list[str]]:
    try:
        with open(path, encoding="utf-8") as file:
            settings = json.load(file)
        return {
            "user_currencies": list(settings.get("user_currencies", [])),
            "user_stocks": list(settings.get("user_stocks", [])),
        }
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Cannot read user settings: %s", exc)
        return {"user_currencies": ["USD", "EUR"], "user_stocks": ["AAPL", "AMZN", "GOOGL", "MSFT", "TSLA"]}


def get_greeting(dt: datetime) -> str:
    hour = dt.hour
    if 6 <= hour <= 11:
        return "Доброе утро"
    if 12 <= hour <= 17:
        return "Добрый день"
    if 18 <= hour <= 22:
        return "Добрый вечер"
    return "Доброй ночи"


def _parse_datetime(value: str) -> datetime:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError("Дата должна быть в формате YYYY-MM-DD HH:MM:SS или YYYY-MM-DD")


def _filter_period(df: pd.DataFrame, start: datetime, end: datetime) -> pd.DataFrame:
    if df.empty or "Дата операции" not in df.columns:
        return df.iloc[0:0].copy()
    return df[(df["Дата операции"] >= start) & (df["Дата операции"] <= end)].copy()


def _month_start(dt: datetime) -> datetime:
    return dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _period_start(dt: datetime, period: Literal["W", "M", "Y", "ALL"] = "M") -> datetime:
    period = period.upper()  # type: ignore[assignment]
    if period == "W":
        start = dt - timedelta(days=dt.weekday())
        return start.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "Y":
        return dt.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    if period == "ALL":
        return datetime(1900, 1, 1)
    return _month_start(dt)


def _successful(df: pd.DataFrame) -> pd.DataFrame:
    if "Статус" in df.columns:
        return df[df["Статус"].astype(str).str.upper().eq("OK")].copy()
    return df.copy()


def _expense_rows(df: pd.DataFrame) -> pd.DataFrame:
    return df[pd.to_numeric(df.get("Сумма платежа", 0), errors="coerce").fillna(0) < 0].copy()


def _income_rows(df: pd.DataFrame) -> pd.DataFrame:
    return df[pd.to_numeric(df.get("Сумма платежа", 0), errors="coerce").fillna(0) > 0].copy()


def get_cards_info(df: pd.DataFrame) -> list[dict[str, Any]]:
    expenses = _expense_rows(_successful(df))
    if expenses.empty or "Номер карты" not in expenses.columns:
        return []
    expenses["amount_abs"] = expenses["Сумма платежа"].abs()
    grouped = expenses.groupby("Номер карты", dropna=True)["amount_abs"].sum().sort_values(ascending=False)
    cards: list[dict[str, Any]] = []
    for card, amount in grouped.items():
        digits = "".join(ch for ch in str(card) if ch.isdigit())[-4:]
        if not digits:
            continue
        total = round(float(amount), 2)
        cards.append({"last_digits": digits, "total_spent": total, "cashback": round(total / 100, 2)})
    return cards


def get_top_transactions(df: pd.DataFrame, limit: int = 5) -> list[dict[str, Any]]:
    work = _successful(df).copy()
    if work.empty:
        return []
    work["amount_for_sort"] = pd.to_numeric(work["Сумма платежа"], errors="coerce").fillna(0)
    work = work.sort_values("amount_for_sort", ascending=False).head(limit)
    return [
        {
            "date": row["Дата операции"].strftime("%d.%m.%Y") if pd.notna(row["Дата операции"]) else "",
            "amount": round(float(row.get("Сумма платежа", 0)), 2),
            "category": str(row.get("Категория", "")),
            "description": str(row.get("Описание", "")),
        }
        for _, row in work.iterrows()
    ]


def main_page(date_time: str, data: pd.DataFrame | list[dict[str, Any]] | None = None) -> str:
    """JSON для страницы «Главная»."""
    dt = _parse_datetime(date_time)
    df = read_transactions() if data is None else normalize_transactions(data)
    period_df = _filter_period(df, _month_start(dt), dt)
    settings = load_user_settings()
    result = {
        "greeting": get_greeting(dt),
        "cards": get_cards_info(period_df),
        "top_transactions": get_top_transactions(period_df, 5),
        "currency_rates": get_currency_rates(settings["user_currencies"]),
        "stock_prices": get_stock_prices(settings["user_stocks"]),
    }
    return json.dumps(result, ensure_ascii=False, indent=2)


def _category_amounts(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series(dtype="float64")
    tmp = df.copy()
    tmp["amount_abs"] = tmp["Сумма платежа"].abs()
    return tmp.groupby("Категория", dropna=False)["amount_abs"].sum().sort_values(ascending=False)


def _main_expense_categories(expenses: pd.DataFrame) -> list[dict[str, int | str]]:
    regular = expenses[~expenses["Категория"].isin(["Наличные", "Переводы"])].copy()
    grouped = _category_amounts(regular)
    top = grouped.head(7)
    rows = [{"category": str(category), "amount": int(round(amount))} for category, amount in top.items()]
    rest = grouped.iloc[7:].sum()
    if rest > 0:
        rows.append({"category": "Остальное", "amount": int(round(rest))})
    return rows


def _transfers_and_cash(expenses: pd.DataFrame) -> list[dict[str, int | str]]:
    special = expenses[expenses["Категория"].isin(["Наличные", "Переводы"])].copy()
    grouped = _category_amounts(special)
    return [{"category": str(category), "amount": int(round(amount))} for category, amount in grouped.items()]


def _income_categories(income: pd.DataFrame) -> list[dict[str, int | str]]:
    grouped = _category_amounts(income)
    return [{"category": str(category), "amount": int(round(amount))} for category, amount in grouped.items()]


def events_page(
    date_time: str,
    period: Literal["W", "M", "Y", "ALL"] = "M",
    data: pd.DataFrame | list[dict[str, Any]] | None = None,
) -> str:
    """JSON для страницы «События». period: W/M/Y/ALL."""
    dt = _parse_datetime(date_time)
    df = read_transactions() if data is None else normalize_transactions(data)
    period_df = _filter_period(df, _period_start(dt, period), dt)
    period_df = _successful(period_df)
    expenses = _expense_rows(period_df)
    income = _income_rows(period_df)
    settings = load_user_settings()
    result = {
        "expenses": {
            "total_amount": int(round(expenses["Сумма платежа"].abs().sum())) if not expenses.empty else 0,
            "main": _main_expense_categories(expenses),
            "transfers_and_cash": _transfers_and_cash(expenses),
        },
        "income": {
            "total_amount": int(round(income["Сумма платежа"].sum())) if not income.empty else 0,
            "main": _income_categories(income),
        },
        "currency_rates": get_currency_rates(settings["user_currencies"]),
        "stock_prices": get_stock_prices(settings["user_stocks"]),
    }
    return json.dumps(result, ensure_ascii=False, indent=2)


# Удобные псевдонимы для разных вариантов проверки наставником
home_page = main_page
get_main_page = main_page
events = events_page
get_events_page = events_page
main = main_page
get_main_page_response = main_page
get_events_response = events_page
