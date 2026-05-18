"""
config/settings.py
Loads and validates all environment variables. Exposes typed constants.
Raises clear errors on startup if required keys are missing.
"""

import os
from datetime import time
from typing import Optional

import pytz
from dotenv import load_dotenv
from loguru import logger

load_dotenv()

# ── Timezone ──────────────────────────────────────────────────────────────────
IST = pytz.timezone("Asia/Kolkata")


def _require(key: str) -> str:
    """Fetch a required env var or raise a descriptive error."""
    value = os.getenv(key)
    if not value:
        raise EnvironmentError(
            f"Required environment variable '{key}' is missing. "
            f"Copy .env.example to .env and fill in all values."
        )
    return value


def _optional(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def _parse_time(value: str, key: str) -> time:
    try:
        h, m = value.strip().split(":")
        return time(int(h), int(m))
    except Exception:
        raise EnvironmentError(
            f"Cannot parse time from '{key}={value}'. Expected format HH:MM (e.g. 09:15)."
        )


# ── Core ──────────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY: str = _require("ANTHROPIC_API_KEY")

# Trading mode — defaults to paper for safety
_raw_mode = os.getenv("TRADING_MODE", "paper").lower().strip()
if _raw_mode not in ("paper", "live"):
    raise EnvironmentError(
        f"TRADING_MODE must be 'paper' or 'live', got '{_raw_mode}'."
    )
TRADING_MODE: str = _raw_mode

# Market
MARKET: str = os.getenv("MARKET", "stocks").lower().strip()
if MARKET not in ("stocks", "crypto"):
    raise EnvironmentError(f"MARKET must be 'stocks' or 'crypto', got '{MARKET}'.")

DEFAULT_SYMBOL: str = os.getenv(
    "DEFAULT_SYMBOL", "NIFTY50" if MARKET == "stocks" else "BTC-INR"
)

# Risk / sizing
try:
    MAX_INVESTMENT_PER_TRADE_INR: float = float(
        os.getenv("MAX_INVESTMENT_PER_TRADE_INR", "500")
    )
except ValueError:
    raise EnvironmentError("MAX_INVESTMENT_PER_TRADE_INR must be a number.")

try:
    STOP_LOSS_PERCENT: float = float(os.getenv("STOP_LOSS_PERCENT", "2.0"))
except ValueError:
    raise EnvironmentError("STOP_LOSS_PERCENT must be a number.")

try:
    MAX_OPEN_TRADES: int = int(os.getenv("MAX_OPEN_TRADES", "3"))
except ValueError:
    raise EnvironmentError("MAX_OPEN_TRADES must be an integer.")

# Scheduler
try:
    CRAWL_INTERVAL_SECONDS: int = int(os.getenv("CRAWL_INTERVAL_SECONDS", "60"))
except ValueError:
    raise EnvironmentError("CRAWL_INTERVAL_SECONDS must be an integer.")

MARKET_OPEN_TIME: time = _parse_time(
    os.getenv("MARKET_OPEN_TIME", "09:15"), "MARKET_OPEN_TIME"
)
MARKET_CLOSE_TIME: time = _parse_time(
    os.getenv("MARKET_CLOSE_TIME", "15:30"), "MARKET_CLOSE_TIME"
)

_raw_days = os.getenv("TRADING_DAYS", "MON,TUE,WED,THU,FRI")
TRADING_DAYS: list[str] = [d.strip().upper() for d in _raw_days.split(",")]

# ── Broker credentials (conditional) ─────────────────────────────────────────
NEWS_API_KEY: str = _require("NEWS_API_KEY")

TELEGRAM_BOT_TOKEN: str = _require("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID: str = _require("TELEGRAM_CHAT_ID")

if MARKET == "stocks":
    if TRADING_MODE == "live":
        UPSTOX_API_KEY: Optional[str] = _require("UPSTOX_API_KEY")
        UPSTOX_API_SECRET: Optional[str] = _require("UPSTOX_API_SECRET")
        UPSTOX_ACCESS_TOKEN: Optional[str] = _require("UPSTOX_ACCESS_TOKEN")
    else:
        UPSTOX_API_KEY = _optional("UPSTOX_API_KEY")
        UPSTOX_API_SECRET = _optional("UPSTOX_API_SECRET")
        UPSTOX_ACCESS_TOKEN = _optional("UPSTOX_ACCESS_TOKEN")
    COINDCX_API_KEY: Optional[str] = None
    COINDCX_SECRET: Optional[str] = None
else:
    if TRADING_MODE == "live":
        COINDCX_API_KEY = _require("COINDCX_API_KEY")
        COINDCX_SECRET = _require("COINDCX_SECRET")
    else:
        COINDCX_API_KEY = _optional("COINDCX_API_KEY")
        COINDCX_SECRET = _optional("COINDCX_SECRET")
    UPSTOX_API_KEY = None
    UPSTOX_API_SECRET = None
    UPSTOX_ACCESS_TOKEN = None


# ── Market hours helper ───────────────────────────────────────────────────────
_DAY_MAP = {
    "MON": 0, "TUE": 1, "WED": 2, "THU": 3,
    "FRI": 4, "SAT": 5, "SUN": 6,
}


def is_market_open() -> bool:
    """Return True only on configured trading days within market hours (IST)."""
    from datetime import datetime
    now_ist = datetime.now(IST)
    weekday = now_ist.weekday()
    allowed_days = {_DAY_MAP[d] for d in TRADING_DAYS if d in _DAY_MAP}
    if weekday not in allowed_days:
        return False
    current_time = now_ist.time().replace(tzinfo=None)
    return MARKET_OPEN_TIME <= current_time <= MARKET_CLOSE_TIME


def log_startup() -> None:
    """Log non-sensitive config summary on startup."""
    logger.info("=" * 60)
    logger.info("Trading Agent Configuration")
    logger.info(f"  Mode       : {TRADING_MODE.upper()}")
    logger.info(f"  Market     : {MARKET}")
    logger.info(f"  Symbol     : {DEFAULT_SYMBOL}")
    logger.info(f"  Max/trade  : ₹{MAX_INVESTMENT_PER_TRADE_INR}")
    logger.info(f"  Stop-loss  : {STOP_LOSS_PERCENT}%")
    logger.info(f"  Max trades : {MAX_OPEN_TRADES}")
    logger.info(f"  Hours      : {MARKET_OPEN_TIME} – {MARKET_CLOSE_TIME} IST")
    logger.info(f"  Crawl every: {CRAWL_INTERVAL_SECONDS}s")
    logger.info("=" * 60)