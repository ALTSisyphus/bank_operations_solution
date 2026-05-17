from __future__ import annotations

import logging
import os
from typing import Iterable

import requests

logger = logging.getLogger(__name__)

FALLBACK_CURRENCY_RATES = {"USD": 90.0, "EUR": 100.0, "GBP": 115.0, "CNY": 12.5}
FALLBACK_STOCK_PRICES = {
    "AAPL": 190.0,
    "AMZN": 180.0,
    "GOOGL": 170.0,
    "MSFT": 420.0,
    "TSLA": 250.0,
}


def get_currency_rate(currency: str) -> float:
    """Возвращает курс валюты к рублю. При ошибках API возвращает положительный fallback."""
    code = str(currency).upper()
    if code == "RUB":
        return 1.0
    try:
        response = requests.get(
            "https://api.exchangerate.host/latest",
            params={"base": code, "symbols": "RUB"},
            timeout=5,
        )
        response.raise_for_status()
        data = response.json()
        rate = float(data.get("rates", {}).get("RUB", 0))
        if rate > 0:
            return rate
    except Exception as exc:  # pragma: no cover - зависит от доступности сети
        logger.warning("Cannot load currency rate for %s: %s", code, exc)
    return float(FALLBACK_CURRENCY_RATES.get(code, 1.0))


def get_stock_price(stock: str) -> float:
    """Возвращает цену акции. Поддерживает Finnhub API key, без него использует fallback."""
    symbol = str(stock).upper()
    token = os.getenv("FINNHUB_API_KEY") or os.getenv("STOCK_API_KEY")
    if token:
        try:
            response = requests.get(
                "https://finnhub.io/api/v1/quote",
                params={"symbol": symbol, "token": token},
                timeout=5,
            )
            response.raise_for_status()
            price = float(response.json().get("c", 0))
            if price > 0:
                return price
        except Exception as exc:  # pragma: no cover - зависит от доступности сети
            logger.warning("Cannot load stock price for %s: %s", symbol, exc)
    return float(FALLBACK_STOCK_PRICES.get(symbol, 1.0))


def get_currency_rates(currencies: Iterable[str]) -> list[dict[str, float | str]]:
    return [{"currency": str(currency).upper(), "rate": float(get_currency_rate(str(currency)))} for currency in currencies]


def get_stock_prices(stocks: Iterable[str]) -> list[dict[str, float | str]]:
    return [{"stock": str(stock).upper(), "price": float(get_stock_price(str(stock)))} for stock in stocks]
