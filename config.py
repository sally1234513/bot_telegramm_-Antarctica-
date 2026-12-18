"""Конфигурация бота: читает переменные из .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
TIMEZONE = os.getenv("TIMEZONE", "Europe/Moscow").strip()
DEFAULT_TIME = os.getenv("DEFAULT_TIME", "09:00").strip()
DATA_FILE = BASE_DIR / "data" / "subscribers.json"
DATES_FILE = BASE_DIR / "dates.json"  # важные даты (праздники, дни рождения)

# На сколько времени «засыпает» бот, если вовремя не проснулся (часы)
CATCH_UP_WINDOW_HOURS = 3
