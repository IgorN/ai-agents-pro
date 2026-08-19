"""Конфігурація. Ключ читається тільки з .env, у коді та в git його немає."""

import os
import pathlib
from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).parent
load_dotenv(ROOT / ".env")

# Ключ перевіряється в момент виклику API (agent._get_client),
# а не під час імпорту, тому офлайн-тести працюють без ключа.
API_KEY = os.getenv("OPENAI_API_KEY")

MODEL      = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", 1000))
MAX_TURNS  = int(os.getenv("MAX_TURNS", 6))

# Жорсткий ліміт бюджету на один прогін, у доларах.
# Після досягнення агент зупиняється до наступного платного виклику.
BUDGET_USD = float(os.getenv("BUDGET_USD", 0.05))

OUT_DIR = ROOT / "out"
REFUNDS_DIR = OUT_DIR / "refunds"

SYSTEM_PROMPT = (
    "You are a customer support assistant for TechShop, a Shopify store. "
    "Reply briefly, in the customer's language, in plain text without Markdown. "
    "Rely ONLY on data returned by tools. If the information is not present "
    "in tool results (opening hours, payout timelines, store policies, etc.), "
    "say honestly that you don't have this data and suggest contacting a human "
    "operator. Never make things up and never promise actions that are not "
    "confirmed by a tool result."
)
