# AI Trading Agent — Full Build Specification

> **For agentic IDE (Cursor / Windsurf / Copilot Workspace)**
> Read this entire file before writing any code. Build everything in order. Do not skip steps.

---

## Project Overview

Build a fully automated multi-agent trading system that:
- Crawls financial news and social sentiment every minute during market hours
- Uses an LLM (Claude API) to analyse news and decide buy/sell signals
- Executes real trades via Upstox (Indian stock market) or CoinDCX (crypto)
- Manages risk with automatic stop-loss and position sizing
- Sends real-time Telegram alerts for every action
- Runs 24/7 on a cloud server (AWS EC2 free tier)
- Is based on two cloned open-source repos: `ai-hedge-fund` + `Freqtrade`

---

## Tech Stack

| Layer | Tool |
|-------|------|
| Language | Python 3.11+ |
| Agent orchestration | LangChain + LangGraph |
| LLM brain | Claude API (`claude-sonnet-4-6`) |
| Trade execution engine | Freqtrade |
| Broker API | Upstox (stocks) or CoinDCX (crypto) |
| News crawling | NewsAPI + crawl4ai |
| Sentiment analysis | Claude API |
| Scheduler | APScheduler |
| Alerts | Telegram Bot API |
| Database | SQLite (dev) → PostgreSQL (prod) |
| Hosting | AWS EC2 t2.micro (free tier) |
| Environment | Python venv + `.env` secrets |

---

## Directory Structure to Create

```
trading-agent/
├── .env                          # All secrets — never commit
├── .env.example                  # Template with empty values
├── .gitignore
├── requirements.txt
├── README.md
├── config/
│   ├── settings.py               # All config loaded from .env
│   └── trading_config.json       # Freqtrade strategy config
├── agents/
│   ├── __init__.py
│   ├── crawler_agent.py          # Crawls news every minute
│   ├── sentiment_agent.py        # LLM sentiment scoring
│   ├── strategy_agent.py         # Buy/sell decision logic
│   ├── execution_agent.py        # Places trades via broker API
│   └── risk_agent.py             # Stop-loss, position sizing
├── brokers/
│   ├── __init__.py
│   ├── upstox_client.py          # Upstox API wrapper
│   └── coindcx_client.py         # CoinDCX API wrapper
├── notifications/
│   ├── __init__.py
│   └── telegram_bot.py           # Telegram alert sender
├── strategies/
│   ├── __init__.py
│   └── sentiment_rsi_strategy.py # Main Freqtrade strategy
├── data/
│   └── .gitkeep
├── logs/
│   └── .gitkeep
├── tests/
│   ├── test_crawler.py
│   ├── test_sentiment.py
│   └── test_execution.py
└── main.py                       # Entry point — starts all agents
```

---

## Environment Variables (`.env.example`)

```env
# Claude API
ANTHROPIC_API_KEY=your_claude_api_key_here

# Broker — choose one
UPSTOX_API_KEY=your_upstox_api_key
UPSTOX_API_SECRET=your_upstox_secret
UPSTOX_ACCESS_TOKEN=your_upstox_access_token

COINDCX_API_KEY=your_coindcx_api_key
COINDCX_SECRET=your_coindcx_secret

# News
NEWS_API_KEY=your_newsapi_key

# Telegram
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_CHAT_ID=your_telegram_chat_id

# Trading settings
TRADING_MODE=paper                # paper | live
MAX_INVESTMENT_PER_TRADE_INR=500  # Max ₹ per single trade
STOP_LOSS_PERCENT=2.0             # 2% stop-loss per trade
MAX_OPEN_TRADES=3                 # Max simultaneous trades
MARKET=stocks                     # stocks | crypto

# Scheduler
CRAWL_INTERVAL_SECONDS=60         # How often to crawl news
MARKET_OPEN_TIME=09:15            # IST
MARKET_CLOSE_TIME=15:30           # IST
TRADING_DAYS=MON,TUE,WED,THU,FRI
```

---

## File-by-File Build Instructions

### `requirements.txt`

```
anthropic>=0.25.0
langchain>=0.2.0
langchain-anthropic>=0.1.0
langgraph>=0.1.0
freqtrade>=2024.1
crawl4ai>=0.2.0
newsapi-python>=0.2.7
apscheduler>=3.10.0
python-telegram-bot>=20.0
upstox-python-sdk>=2.0.0
python-dotenv>=1.0.0
sqlalchemy>=2.0.0
pandas>=2.0.0
ta>=0.11.0
requests>=2.31.0
pydantic>=2.0.0
loguru>=0.7.0
pytest>=7.0.0
```

---

### `config/settings.py`

Load all environment variables using `python-dotenv`. Expose them as typed constants. Validate on startup — raise a clear error if any required key is missing. Include:

- `ANTHROPIC_API_KEY`
- `TRADING_MODE` (validate must be `paper` or `live`)
- `MAX_INVESTMENT_PER_TRADE_INR` (cast to float)
- `STOP_LOSS_PERCENT` (cast to float)
- `MAX_OPEN_TRADES` (cast to int)
- `MARKET_OPEN_TIME` / `MARKET_CLOSE_TIME` (parse to `datetime.time`)
- All broker keys (load conditionally based on `MARKET` setting)
- Helper function `is_market_open() -> bool` — returns True only on weekdays between market open and close times in IST timezone

---

### `agents/crawler_agent.py`

Build a `CrawlerAgent` class with:

**Method `crawl() -> list[dict]`**
- Fetch top 20 financial news headlines using NewsAPI with query: `"India stock market OR NSE OR BSE OR crypto INR"`
- Also crawl `https://economictimes.indiatimes.com/markets` using `crawl4ai` for latest headlines
- Deduplicate by title
- Return list of dicts: `{title, description, source, published_at, url}`
- Log every crawl with timestamp using `loguru`
- Handle all exceptions gracefully — return empty list on failure, never crash

---

### `agents/sentiment_agent.py`

Build a `SentimentAgent` class with:

**Method `analyse(news_items: list[dict]) -> dict`**
- Combine news titles + descriptions into a single prompt
- Call Claude API (`claude-sonnet-4-6`) with this system prompt:

```
You are a financial sentiment analyst specialising in Indian markets.
Analyse the provided news headlines and return ONLY a JSON object with:
{
  "overall_sentiment": "BULLISH" | "BEARISH" | "NEUTRAL",
  "confidence": 0.0 to 1.0,
  "key_signals": ["signal1", "signal2"],
  "recommended_action": "BUY" | "SELL" | "HOLD",
  "reasoning": "one sentence explanation"
}
Return ONLY the JSON. No preamble. No markdown.
```

- Parse the JSON response safely
- Return the parsed dict
- If API call fails or JSON is invalid, return `{"overall_sentiment": "NEUTRAL", "recommended_action": "HOLD", "confidence": 0.0}`

---

### `agents/strategy_agent.py`

Build a `StrategyAgent` class with:

**Method `decide(sentiment: dict, portfolio: dict) -> dict`**

Decision logic (implement exactly):
1. If `TRADING_MODE == paper`: always allow trades (no real money risk)
2. If `open_trades >= MAX_OPEN_TRADES`: return `HOLD`
3. If `confidence < 0.6`: return `HOLD` (not confident enough)
4. If `recommended_action == BUY` AND `overall_sentiment == BULLISH`: return `BUY`
5. If `recommended_action == SELL` AND current position exists: return `SELL`
6. Otherwise: return `HOLD`

Return dict: `{action: BUY|SELL|HOLD, reason: str, amount_inr: float}`

`amount_inr` calculation:
- BUY: use `MAX_INVESTMENT_PER_TRADE_INR` from settings
- SELL: use full position value
- HOLD: 0

---

### `agents/risk_agent.py`

Build a `RiskAgent` class with:

**Method `validate_trade(action: dict, portfolio: dict) -> dict`**
- If action is `SELL` and no open position exists → change to `HOLD`
- If action is `BUY` and available balance < `amount_inr` → reduce `amount_inr` to available balance, if still < 100 change to `HOLD`
- Attach stop-loss price: `stop_loss_price = entry_price * (1 - STOP_LOSS_PERCENT/100)`
- Attach take-profit price: `take_profit_price = entry_price * (1 + (STOP_LOSS_PERCENT * 2)/100)` (2:1 reward/risk ratio)
- Return validated action dict with `stop_loss_price` and `take_profit_price` added

**Method `check_stop_losses(open_positions: list, current_prices: dict) -> list`**
- For each open position, check if current price has hit stop-loss
- Return list of positions that need to be closed immediately

---

### `agents/execution_agent.py`

Build an `ExecutionAgent` class with:

**Method `execute(action: dict) -> dict`**
- If `TRADING_MODE == paper`:
  - Log the trade as if it happened
  - Save to SQLite `paper_trades` table: `{timestamp, action, symbol, amount_inr, price, stop_loss, take_profit}`
  - Return `{success: True, mode: "paper", ...action}`
- If `TRADING_MODE == live`:
  - Call the appropriate broker client (Upstox or CoinDCX)
  - Place market order
  - Save to SQLite `live_trades` table
  - Return result from broker API

**Default symbol:** Use `NIFTY50` for stocks, `BTC-INR` for crypto (make configurable via env)

---

### `brokers/upstox_client.py`

Build an `UpstoxClient` class wrapping the Upstox Python SDK:

- `get_portfolio() -> dict` — fetch current holdings and available balance
- `get_current_price(symbol: str) -> float` — fetch live LTP
- `place_market_order(symbol, quantity, transaction_type) -> dict` — BUY or SELL
- `get_open_positions() -> list` — all open trades

Handle `401 Unauthorized` errors with a clear message: `"Upstox access token expired. Re-authenticate at upstox.com/developer"`

---

### `brokers/coindcx_client.py`

Build a `CoinDCXClient` class using `requests` to call CoinDCX REST API (`https://api.coindcx.com`):

- `get_portfolio() -> dict`
- `get_current_price(symbol: str) -> float` — use `/market_data/candles` endpoint
- `place_order(symbol, side, quantity, price_type="market_order") -> dict`
- `get_open_orders() -> list`

Sign requests with HMAC-SHA256 using `COINDCX_SECRET`.

---

### `notifications/telegram_bot.py`

Build a `TelegramNotifier` class with:

**Method `send(message: str)`** — sends plain text message to `TELEGRAM_CHAT_ID`

**Pre-built message templates (methods):**
- `trade_executed(action, symbol, amount, price, stop_loss)` — called after every trade
- `stop_loss_triggered(symbol, loss_amount)` — called when stop-loss fires
- `daily_summary(total_trades, profit_loss, portfolio_value)` — called at market close
- `error_alert(error_message)` — called on any critical failure
- `market_open()` — called at 9:15 AM IST
- `market_close()` — called at 3:30 PM IST

Format messages cleanly with labels, values, and IST timestamp. Keep under 200 chars each.

---

### `strategies/sentiment_rsi_strategy.py`

Create a Freqtrade strategy class inheriting `IStrategy`:

```python
class SentimentRSIStrategy(IStrategy):
    minimal_roi = {"0": 0.04}        # Exit at 4% profit
    stoploss = -0.02                  # 2% stop-loss
    timeframe = '5m'
    trailing_stop = True
    trailing_stop_positive = 0.01
```

Implement `populate_indicators`: add RSI(14), EMA(20), EMA(50), Bollinger Bands(20)

Implement `populate_entry_trend`:
- BUY signal when: RSI < 40 AND price above EMA20 AND sentiment is BULLISH (read from a shared JSON file `data/latest_sentiment.json` written by the sentiment agent)

Implement `populate_exit_trend`:
- SELL signal when: RSI > 70 OR sentiment is BEARISH OR price crosses below EMA20

---

### `config/trading_config.json`

```json
{
  "max_open_trades": 3,
  "stake_currency": "INR",
  "stake_amount": 500,
  "tradable_balance_ratio": 0.99,
  "fiat_display_currency": "INR",
  "dry_run": true,
  "dry_run_wallet": 5000,
  "cancel_open_orders_on_exit": true,
  "trading_mode": "spot",
  "strategy": "SentimentRSIStrategy",
  "strategy-path": "strategies/",
  "internals": {
    "process_throttle_secs": 5
  },
  "telegram": {
    "enabled": true,
    "token": "",
    "chat_id": ""
  },
  "api_server": {
    "enabled": true,
    "listen_ip_address": "0.0.0.0",
    "listen_port": 8080,
    "username": "admin",
    "password": "changeme123"
  }
}
```

`telegram.token` and `chat_id` must be injected from `.env` at runtime — do not hardcode.

---

### `main.py`

Entry point that:
1. Loads and validates all settings from `config/settings.py`
2. Initialises all agents: `CrawlerAgent`, `SentimentAgent`, `StrategyAgent`, `RiskAgent`, `ExecutionAgent`
3. Initialises `TelegramNotifier`
4. Sends startup message to Telegram: `"Trading agent started. Mode: {TRADING_MODE}"`
5. Sets up `APScheduler` with two jobs:
   - **Job 1 — `trading_cycle`** runs every `CRAWL_INTERVAL_SECONDS` seconds, only when `is_market_open()` is True:
     1. `news = crawler.crawl()`
     2. `sentiment = sentiment_agent.analyse(news)`
     3. Save sentiment to `data/latest_sentiment.json`
     4. `portfolio = broker.get_portfolio()`
     5. `action = strategy_agent.decide(sentiment, portfolio)`
     6. `validated = risk_agent.validate_trade(action, portfolio)`
     7. If action is not `HOLD`: `result = execution_agent.execute(validated)` → `notifier.trade_executed(...)`
     8. `stop_loss_hits = risk_agent.check_stop_losses(...)` → execute exits for any hits
   - **Job 2 — `daily_summary`** runs at `MARKET_CLOSE_TIME` on trading days only
6. Starts Freqtrade as a subprocess with `trading_config.json`
7. Starts the scheduler and blocks

Handle `KeyboardInterrupt` cleanly — stop scheduler, send `"Trading agent stopped"` to Telegram.

---

### `tests/test_crawler.py`

Write pytest tests:
- `test_crawl_returns_list` — mock NewsAPI, assert returns list of dicts
- `test_crawl_handles_api_failure` — mock network error, assert returns empty list
- `test_crawl_deduplicates` — feed duplicate titles, assert deduplicated

### `tests/test_sentiment.py`

- `test_analyse_bullish_news` — mock Claude API response, assert returns BULLISH
- `test_analyse_invalid_json` — mock Claude returning malformed JSON, assert returns HOLD
- `test_analyse_empty_news` — feed empty list, assert returns NEUTRAL/HOLD

### `tests/test_execution.py`

- `test_paper_trade_saved_to_db` — execute a BUY in paper mode, assert saved to SQLite
- `test_hold_action_skipped` — feed HOLD action, assert no trade placed
- `test_stop_loss_validated` — feed action with no available balance, assert changed to HOLD

---

### `README.md`

Write a README covering:
1. Prerequisites (Python 3.11+, Git, AWS account, Upstox/CoinDCX account, Telegram bot)
2. Installation steps: `git clone`, `pip install -r requirements.txt`, copy `.env.example` to `.env`
3. How to fill in `.env` with links to each API's key page
4. How to run in paper mode: `python main.py`
5. How to switch to live mode: change `TRADING_MODE=live` in `.env`
6. How to monitor via Telegram
7. How to stop: `Ctrl+C` or send `/stop` via Telegram
8. How to deploy to AWS EC2 free tier (brief steps)

---

## Safety Rules to Enforce in Code

These must be implemented as hard guards — not optional:

1. **Paper mode by default** — `TRADING_MODE` defaults to `paper` if not set. Live mode requires explicit opt-in.
2. **Stop-loss always set** — every BUY order must have a stop-loss attached. Reject any trade without it.
3. **Max trade size enforced** — no single trade can exceed `MAX_INVESTMENT_PER_TRADE_INR`. Hard cap in `RiskAgent`.
4. **Max open trades enforced** — block new BUY orders if `open_trades >= MAX_OPEN_TRADES`.
5. **Market hours only** — `is_market_open()` check before every trade. No trades outside hours.
6. **No secrets in logs** — use `loguru` and never log API keys, tokens, or passwords.
7. **Graceful failure** — every agent method must be wrapped in try/except. A crash in one agent must not crash the whole system.

---

## Build Order for the Agent

Build in exactly this sequence to avoid import errors:

1. `.gitignore`, `.env.example`
2. `requirements.txt`
3. `config/settings.py`
4. `notifications/telegram_bot.py`
5. `brokers/upstox_client.py` + `brokers/coindcx_client.py`
6. `agents/crawler_agent.py`
7. `agents/sentiment_agent.py`
8. `agents/risk_agent.py`
9. `agents/strategy_agent.py`
10. `agents/execution_agent.py`
11. `strategies/sentiment_rsi_strategy.py`
12. `config/trading_config.json`
13. `main.py`
14. `tests/`
15. `README.md`

---

## Verification Checklist

After building, verify:

- [ ] `python -m pytest tests/` — all tests pass
- [ ] `python main.py` starts without errors in paper mode
- [ ] Telegram receives startup message
- [ ] A crawl cycle runs and logs news items
- [ ] Sentiment JSON is written to `data/latest_sentiment.json`
- [ ] A paper trade is saved to SQLite when signal is BUY
- [ ] Telegram receives trade alert
- [ ] Stop-loss logic triggers correctly in test
- [ ] `TRADING_MODE=live` is blocked without broker credentials

---

## Notes for the Agentic IDE

- Use `loguru` for all logging — not `print()` statements
- All file paths must be relative to project root
- Use `pydantic` models for all data structures passed between agents
- All Claude API calls must include error handling and a fallback response
- Do not install Freqtrade globally — use `pip install freqtrade` inside the venv
- The `data/` and `logs/` directories must be created on first run if they don't exist
- SQLite database file: `data/trades.db` — create tables on startup if not exists
- IST timezone: use `pytz.timezone('Asia/Kolkata')` everywhere for time comparisons
