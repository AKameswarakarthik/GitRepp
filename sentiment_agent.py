"""
agents/sentiment_agent.py
Uses Claude API to analyse news sentiment and recommend a trading action.
"""

import json
from typing import Any

import anthropic
from loguru import logger

import config.settings as settings

SYSTEM_PROMPT = """You are a financial sentiment analyst specialising in Indian markets.
Analyse the provided news headlines and return ONLY a JSON object with:
{
  "overall_sentiment": "BULLISH" | "BEARISH" | "NEUTRAL",
  "confidence": 0.0 to 1.0,
  "key_signals": ["signal1", "signal2"],
  "recommended_action": "BUY" | "SELL" | "HOLD",
  "reasoning": "one sentence explanation"
}
Return ONLY the JSON. No preamble. No markdown."""

FALLBACK_RESPONSE: dict[str, Any] = {
    "overall_sentiment": "NEUTRAL",
    "confidence": 0.0,
    "key_signals": [],
    "recommended_action": "HOLD",
    "reasoning": "Fallback: API unavailable or invalid response.",
}


class SentimentAgent:
    """Calls Claude to score news sentiment."""

    MODEL = "claude-sonnet-4-6"

    def __init__(self) -> None:
        self._client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    def _build_prompt(self, news_items: list[dict]) -> str:
        if not news_items:
            return "No news available. Return NEUTRAL/HOLD with confidence 0."
        lines = []
        for i, item in enumerate(news_items[:30], start=1):
            title = item.get("title", "").strip()
            desc = item.get("description", "").strip()
            lines.append(f"{i}. {title}" + (f" — {desc}" if desc else ""))
        return "Analyse these Indian market news headlines:\n\n" + "\n".join(lines)

    def analyse(self, news_items: list[dict]) -> dict:
        """
        Analyse news items and return a sentiment dict.
        Always returns a valid dict — never raises.
        """
        try:
            prompt = self._build_prompt(news_items)
            message = self._client.messages.create(
                model=self.MODEL,
                max_tokens=512,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = message.content[0].text.strip()
            # Strip accidental markdown fences
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            result: dict = json.loads(raw)
            # Validate required keys
            required = {"overall_sentiment", "confidence", "recommended_action"}
            if not required.issubset(result.keys()):
                raise ValueError(f"Missing keys in response: {result}")
            logger.info(
                f"[SentimentAgent] {result['overall_sentiment']} | "
                f"confidence={result['confidence']:.2f} | "
                f"action={result['recommended_action']}"
            )
            return result
        except json.JSONDecodeError as exc:
            logger.error(f"[SentimentAgent] JSON parse error: {exc}")
            return dict(FALLBACK_RESPONSE)
        except anthropic.APIError as exc:
            logger.error(f"[SentimentAgent] Claude API error: {exc}")
            return dict(FALLBACK_RESPONSE)
        except Exception as exc:
            logger.error(f"[SentimentAgent] Unexpected error: {exc}")
            return dict(FALLBACK_RESPONSE)