"""
brokers/coindcx_client.py
Calls CoinDCX REST API using HMAC-SHA256 signed requests.
"""

import hashlib
import hmac
import json
import time
from typing import Optional

import requests
from loguru import logger

import config.settings as settings

BASE_URL = "https://api.coindcx.com"


class CoinDCXClient:
    """Wrapper for CoinDCX REST API."""

    def __init__(self) -> None:
        self._api_key = settings.COINDCX_API_KEY or ""
        self._secret = settings.COINDCX_SECRET or ""

    # ── Auth helpers ──────────────────────────────────────────────────────────

    def _sign(self, payload: dict) -> dict:
        """Return signed headers for authenticated endpoints."""
        body = json.dumps(payload, separators=(",", ":"))
        signature = hmac.new(
            self._secret.encode("utf-8"),
            body.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return {
            "Content-Type": "application/json",
            "X-AUTH-APIKEY": self._api_key,
            "X-AUTH-SIGNATURE": signature,
        }

    def _post(self, endpoint: str, payload: dict) -> Optional[dict]:
        try:
            headers = self._sign(payload)
            resp = requests.post(
                BASE_URL + endpoint,
                json=payload,
                headers=headers,
                timeout=10,
            )
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.HTTPError as exc:
            logger.error(f"CoinDCX HTTP error {exc.response.status_code}: {exc}")
            return None
        except Exception as exc:
            logger.error(f"CoinDCX request failed: {exc}")
            return None

    def _get_public(self, endpoint: str, params: dict | None = None) -> Optional[dict]:
        try:
            resp = requests.get(BASE_URL + endpoint, params=params, timeout=10)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            logger.error(f"CoinDCX public GET failed: {exc}")
            return None

    # ── Public methods ────────────────────────────────────────────────────────

    def get_portfolio(self) -> dict:
        """Return balances from the user's CoinDCX account."""
        if settings.TRADING_MODE == "paper":
            return {
                "available_balance": settings.MAX_INVESTMENT_PER_TRADE_INR * 10,
                "holdings": [],
                "open_trades": 0,
            }
        payload = {"timestamp": int(time.time() * 1000)}
        data = self._post("/exchange/v1/users/balances", payload)
        if data is None:
            return {"available_balance": 0.0, "holdings": [], "open_trades": 0}
        holdings = [
            {
                "symbol": b.get("currency"),
                "balance": float(b.get("balance", 0)),
                "locked_balance": float(b.get("locked_balance", 0)),
            }
            for b in data
            if float(b.get("balance", 0)) > 0
        ]
        inr = next(
            (float(b.get("balance", 0)) for b in data if b.get("currency") == "INR"),
            0.0,
        )
        return {
            "available_balance": inr,
            "holdings": holdings,
            "open_trades": len(holdings),
        }

    def get_current_price(self, symbol: str) -> float:
        """Return latest price using market candles endpoint."""
        if settings.TRADING_MODE == "paper":
            return 100.0  # Placeholder
        data = self._get_public(
            "/market_data/candles",
            params={"pair": symbol, "interval": "1m", "limit": 1},
        )
        if not data or not isinstance(data, list) or len(data) == 0:
            return 0.0
        # Each candle: [time, open, high, low, close, volume]
        try:
            return float(data[-1][4])  # close price
        except (IndexError, TypeError, ValueError) as exc:
            logger.error(f"Price parse error for {symbol}: {exc}")
            return 0.0

    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        price_type: str = "market_order",
    ) -> dict:
        """
        Place an order.
        side: 'buy' | 'sell'
        price_type: 'market_order' | 'limit_order'
        """
        if settings.TRADING_MODE == "paper":
            logger.warning("place_order called in paper mode.")
            return {"success": False, "error": "paper mode"}
        payload = {
            "side": side.lower(),
            "order_type": price_type,
            "market": symbol,
            "total_quantity": quantity,
            "timestamp": int(time.time() * 1000),
        }
        data = self._post("/exchange/v1/orders/create", payload)
        if data is None:
            return {"success": False, "error": "API call failed"}
        logger.info(f"CoinDCX order: {side} {quantity} {symbol}")
        return {"success": True, "order": data}

    def get_open_orders(self) -> list:
        """Return all currently open orders."""
        if settings.TRADING_MODE == "paper":
            return []
        payload = {"timestamp": int(time.time() * 1000)}
        data = self._post("/exchange/v1/orders/active_orders", payload)
        if data is None:
            return []
        return data if isinstance(data, list) else []