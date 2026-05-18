"""
notifications/telegram_bot.py
Sends Telegram alerts for all trading events.
"""

from datetime import datetime
from typing import Optional

import pytz
import requests
from loguru import logger

import config.settings as settings

IST = pytz.timezone("Asia/Kolkata")


def _now_ist() -> str:
    return datetime.now(IST).strftime("%d-%b %H:%M IST")


class TelegramNotifier:
    """Sends messages to a Telegram chat via Bot API."""

    BASE_URL = "https://api.telegram.org/bot{token}/sendMessage"

    def __init__(self) -> None:
        self._token = settings.TELEGRAM_BOT_TOKEN
        self._chat_id = settings.TELEGRAM_CHAT_ID
        self._url = self.BASE_URL.format(token=self._token)

    # ── Core sender ───────────────────────────────────────────────────────────

    def send(self, message: str) -> bool:
        """Send plain text message. Returns True on success."""
        try:
            resp = requests.post(
                self._url,
                json={"chat_id": self._chat_id, "text": message},
                timeout=10,
            )
            resp.raise_for_status()
            return True
        except Exception as exc:
            # Log without exposing token
            logger.error(f"Telegram send failed: {type(exc).__name__}: {exc}")
            return False

    # ── Pre-built templates ───────────────────────────────────────────────────

    def trade_executed(
        self,
        action: str,
        symbol: str,
        amount: float,
        price: float,
        stop_loss: float,
    ) -> bool:
        emoji = "🟢" if action == "BUY" else "🔴"
        msg = (
            f"{emoji} TRADE | {action} {symbol}\n"
            f"Amt: ₹{amount:.0f} @ ₹{price:.2f}\n"
            f"SL: ₹{stop_loss:.2f} | {_now_ist()}"
        )
        return self.send(msg)

    def stop_loss_triggered(self, symbol: str, loss_amount: float) -> bool:
        msg = (
            f"⚠️ STOP-LOSS | {symbol}\n"
            f"Loss: ₹{loss_amount:.2f} | {_now_ist()}"
        )
        return self.send(msg)

    def daily_summary(
        self, total_trades: int, profit_loss: float, portfolio_value: float
    ) -> bool:
        sign = "+" if profit_loss >= 0 else ""
        msg = (
            f"📊 DAILY SUMMARY | {_now_ist()}\n"
            f"Trades: {total_trades} | P&L: {sign}₹{profit_loss:.2f}\n"
            f"Portfolio: ₹{portfolio_value:.2f}"
        )
        return self.send(msg)

    def error_alert(self, error_message: str) -> bool:
        # Truncate to keep under 200 chars; never expose secrets
        safe = str(error_message)[:120]
        msg = f"🚨 ERROR | {_now_ist()}\n{safe}"
        return self.send(msg)

    def market_open(self) -> bool:
        msg = f"🔔 Market OPEN | Mode: {settings.TRADING_MODE.upper()} | {_now_ist()}"
        return self.send(msg)

    def market_close(self) -> bool:
        msg = f"🔕 Market CLOSED | {_now_ist()}"
        return self.send(msg)

    def startup(self) -> bool:
        msg = (
            f"🤖 Trading agent started.\n"
            f"Mode: {settings.TRADING_MODE.upper()} | Market: {settings.MARKET}\n"
            f"{_now_ist()}"
        )
        return self.send(msg)

    def shutdown(self) -> bool:
        msg = f"🛑 Trading agent stopped. | {_now_ist()}"
        return self.send(msg)