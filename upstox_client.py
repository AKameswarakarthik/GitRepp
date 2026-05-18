"""
brokers/upstox_client.py
Wraps the Upstox Python SDK for portfolio, pricing, and order placement.
"""

from typing import Optional
from loguru import logger

import config.settings as settings


class UpstoxAuthError(Exception):
    """Raised when Upstox returns 401 Unauthorized."""


class UpstoxClient:
    """Thin wrapper around the Upstox Python SDK."""

    def __init__(self) -> None:
        self._api_key = settings.UPSTOX_API_KEY
        self._api_secret = settings.UPSTOX_API_SECRET
        self._access_token = settings.UPSTOX_ACCESS_TOKEN
        self._sdk = None
        if settings.TRADING_MODE == "live":
            self._init_sdk()

    # ── Initialisation ────────────────────────────────────────────────────────

    def _init_sdk(self) -> None:
        try:
            import upstox_client  # type: ignore
            configuration = upstox_client.Configuration()
            configuration.access_token = self._access_token
            self._sdk = upstox_client.PortfolioApi(
                upstox_client.ApiClient(configuration)
            )
            logger.info("Upstox SDK initialised.")
        except Exception as exc:
            logger.error(f"Upstox SDK init failed: {exc}")
            self._sdk = None

    def _handle_401(self, exc: Exception) -> None:
        msg = str(exc)
        if "401" in msg or "Unauthorized" in msg.lower():
            raise UpstoxAuthError(
                "Upstox access token expired. "
                "Re-authenticate at https://upstox.com/developer"
            )
        raise exc

    # ── Public methods ────────────────────────────────────────────────────────

    def get_portfolio(self) -> dict:
        """Return current holdings and available balance."""
        if settings.TRADING_MODE == "paper":
            return {
                "available_balance": settings.MAX_INVESTMENT_PER_TRADE_INR * 10,
                "holdings": [],
                "open_trades": 0,
            }
        try:
            import upstox_client  # type: ignore
            resp = self._sdk.get_holdings(api_version="2.0")
            holdings = []
            for h in (resp.data or []):
                holdings.append(
                    {
                        "symbol": h.tradingsymbol,
                        "quantity": h.quantity,
                        "average_price": h.average_price,
                        "current_value": h.last_price * h.quantity,
                    }
                )
            funds_api = upstox_client.UserApi(self._sdk.api_client)
            funds_resp = funds_api.get_fund_and_margin(api_version="2.0", segment="SEC")
            available = funds_resp.data.equity.available_margin if funds_resp.data else 0
            return {
                "available_balance": float(available),
                "holdings": holdings,
                "open_trades": len(holdings),
            }
        except Exception as exc:
            self._handle_401(exc)
            logger.error(f"get_portfolio failed: {exc}")
            return {"available_balance": 0.0, "holdings": [], "open_trades": 0}

    def get_current_price(self, symbol: str) -> float:
        """Return last traded price for a symbol."""
        if settings.TRADING_MODE == "paper":
            return 100.0  # Placeholder for paper mode
        try:
            import upstox_client  # type: ignore
            market_api = upstox_client.MarketQuoteApi(self._sdk.api_client)
            resp = market_api.get_full_market_quote(
                symbol=f"NSE_EQ|{symbol}", api_version="2.0"
            )
            return float(resp.data[f"NSE_EQ:{symbol}"].last_price)
        except Exception as exc:
            self._handle_401(exc)
            logger.error(f"get_current_price({symbol}) failed: {exc}")
            return 0.0

    def place_market_order(
        self, symbol: str, quantity: int, transaction_type: str
    ) -> dict:
        """
        Place a market order.
        transaction_type: 'BUY' or 'SELL'
        """
        if settings.TRADING_MODE == "paper":
            logger.warning(
                "place_market_order called in paper mode — use ExecutionAgent instead."
            )
            return {"success": False, "error": "paper mode"}
        try:
            import upstox_client  # type: ignore
            order_api = upstox_client.OrderApi(self._sdk.api_client)
            body = upstox_client.PlaceOrderRequest(
                quantity=quantity,
                product="D",  # Delivery
                validity="DAY",
                price=0,
                tag="trading-agent",
                instrument_token=f"NSE_EQ|{symbol}",
                order_type="MARKET",
                transaction_type=transaction_type.upper(),
                disclosed_quantity=0,
                trigger_price=0,
                is_amo=False,
            )
            resp = order_api.place_order(body=body, api_version="2.0")
            logger.info(f"Order placed: {transaction_type} {quantity} {symbol}")
            return {"success": True, "order_id": resp.data.order_id}
        except Exception as exc:
            self._handle_401(exc)
            logger.error(f"place_market_order failed: {exc}")
            return {"success": False, "error": str(exc)}

    def get_open_positions(self) -> list:
        """Return all open/intraday positions."""
        if settings.TRADING_MODE == "paper":
            return []
        try:
            import upstox_client  # type: ignore
            pos_api = upstox_client.PortfolioApi(self._sdk.api_client)
            resp = pos_api.get_positions(api_version="2.0")
            positions = []
            for p in (resp.data or []):
                if p.quantity != 0:
                    positions.append(
                        {
                            "symbol": p.tradingsymbol,
                            "quantity": p.quantity,
                            "average_price": p.average_price,
                            "current_price": p.last_price,
                        }
                    )
            return positions
        except Exception as exc:
            self._handle_401(exc)
            logger.error(f"get_open_positions failed: {exc}")
            return []