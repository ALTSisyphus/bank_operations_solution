from __future__ import annotations

import json
import logging
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

logger = logging.getLogger(__name__)
REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports"
REPORTS_DIR.mkdir(exist_ok=True)


def report_to_file(filename: str | None = None):
    """Декоратор для записи результата отчета в файл.

    Может использоваться как @report_to_file и как @report_to_file("name.json").
    """

    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            result = func(*args, **kwargs)
            out_name = filename or f"{func.__name__}_report.json"
            path = Path(out_name)
            if not path.is_absolute():
                path = REPORTS_DIR / path
            if isinstance(result, pd.DataFrame):
                text = result.to_json(orient="records", force_ascii=False, date_format="iso", indent=2)
            else:
                text = json.dumps(result, ensure_ascii=False, default=str, indent=2)
            path.write_text(text, encoding="utf-8")
            return result

        return wrapper

    if callable(filename):  # @report_to_file без скобок
        func = filename
        filename = None
        return decorator(func)  # type: ignore[arg-type]
    return decorator


def _prepare(transactions: pd.DataFrame, date: Optional[str]) -> pd.DataFrame:
    end = pd.to_datetime(date or datetime.now(), dayfirst=True, errors="coerce")
    if pd.isna(end):
        raise ValueError("Некорректная дата")
    start = end - pd.DateOffset(months=3)
    df = transactions.copy()
    df["Дата операции"] = pd.to_datetime(df["Дата операции"], dayfirst=True, errors="coerce")
    df["Сумма платежа"] = pd.to_numeric(df["Сумма платежа"], errors="coerce").fillna(0)
    df = df[(df["Дата операции"] >= start) & (df["Дата операции"] <= end)]
    df = df[df["Сумма платежа"] < 0].copy()
    df["Траты"] = df["Сумма платежа"].abs()
    return df


@report_to_file
def spending_by_category(transactions: pd.DataFrame, category: str, date: Optional[str] = None) -> pd.DataFrame:
    df = _prepare(transactions, date)
    result = df[df["Категория"].astype(str).str.casefold() == category.casefold()].copy()
    return result[["Дата операции", "Категория", "Описание", "Сумма платежа", "Траты"]]


@report_to_file
def spending_by_weekday(transactions: pd.DataFrame, date: Optional[str] = None) -> pd.DataFrame:
    df = _prepare(transactions, date)
    if df.empty:
        return pd.DataFrame(columns=["День недели", "Средние траты"])
    weekday_names = {0: "Понедельник", 1: "Вторник", 2: "Среда", 3: "Четверг", 4: "Пятница", 5: "Суббота", 6: "Воскресенье"}
    df["День недели"] = df["Дата операции"].dt.weekday.map(weekday_names)
    result = df.groupby("День недели", as_index=False)["Траты"].mean()
    result["Средние траты"] = result["Траты"].round(2)
    return result[["День недели", "Средние траты"]]


@report_to_file
def spending_by_workday(transactions: pd.DataFrame, date: Optional[str] = None) -> pd.DataFrame:
    df = _prepare(transactions, date)
    if df.empty:
        return pd.DataFrame(columns=["Тип дня", "Средние траты"])
    df["Тип дня"] = df["Дата операции"].dt.weekday.map(lambda day: "Выходной" if day >= 5 else "Рабочий")
    result = df.groupby("Тип дня", as_index=False)["Траты"].mean()
    result["Средние траты"] = result["Траты"].round(2)
    return result[["Тип дня", "Средние траты"]]
