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

# Имена (можно переопределить в .env)
HER_NAME = os.getenv("HER_NAME", "Полина").strip() or "Полина"
HER_NAME_GEN = os.getenv("HER_NAME_GEN", "Полины").strip() or "Полины"  # «Роза для …»
HIS_NAME = os.getenv("HIS_NAME", "Егор").strip() or "Егор"

# Ласкательные слова: как Егор называет Полину
NICKNAMES_HER = ["кот", "коть", "кис", "родная", "любимая", "милая",
                 "кисунь", "кицунэ", "солнышко"]
# ... и как Полина называет Егора (бот подписывается так)
NICKNAMES_HIM = ["кот", "милый", "любимый", "пупс", "малыш", "коть"]

# ID Telegram админа (Егора). Пусто = первым /start становится админ.
# Узнать свой ID: команда /myid в боте.
_admin = os.getenv("ADMIN_ID", "").strip()
ADMIN_ID = int(_admin) if _admin.isdigit() else None
