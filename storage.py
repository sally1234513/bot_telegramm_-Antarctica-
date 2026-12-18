"""Хранение подписчиков в простом JSON-файле."""
import json
import re
from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from pathlib import Path

from config import DATA_FILE, DEFAULT_TIME

_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]?\d)$")


@dataclass
class Subscriber:
    name: str = ""
    time: str = DEFAULT_TIME
    countdown: str | None = None          # ISO-дата, например "2026-12-31"
    subscribed: bool = True
    last_sent: str | None = None          # ISO-дата последней отправки
    last_pick: dict = field(default_factory=dict)  # индексы последних сообщений
    rose_start: str | None = None         # ISO-дата посадки розы
    rose_origin: str = ""                 # "bot" | "meeting"

    @property
    def countdown_date(self) -> date | None:
        return date.fromisoformat(self.countdown) if self.countdown else None


def normalize_time(raw: str) -> str | None:
    """'9:5' -> '09:05'; None, если формат неверный."""
    m = _TIME_RE.match(raw.strip())
    if not m:
        return None
    return f"{int(m.group(1)):02d}:{int(m.group(2)):02d}"


def parse_date(raw: str) -> date | None:
    """Принимает '31.12.2026' или '2026-12-31'."""
    raw = raw.strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


class Storage:
    def __init__(self, path: Path = DATA_FILE):
        self.path = path
        self._subs: dict[str, Subscriber] = {}
        self.admin_id: int | None = None
        self.bot_launch: str = date.today().isoformat()
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            for chat_id, data in raw.get("subscribers", {}).items():
                self._subs[chat_id] = Subscriber(**data)
            admin = raw.get("admin_id")
            self.admin_id = int(admin) if admin is not None else None
            self.bot_launch = raw.get("bot_launch") or date.today().isoformat()
        except (json.JSONDecodeError, TypeError, KeyError, ValueError):
            # повреждённый файл не должен ронять бота
            pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "admin_id": self.admin_id,
            "bot_launch": self.bot_launch,
            "subscribers": {cid: asdict(s) for cid, s in self._subs.items()},
        }
        self.path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def set_admin(self, chat_id: int) -> None:
        self.admin_id = chat_id
        self.save()

    def get(self, chat_id: int) -> Subscriber | None:
        return self._subs.get(str(chat_id))

    def upsert(self, chat_id: int, **kwargs) -> Subscriber:
        sub = self.get(chat_id) or Subscriber()
        for key, value in kwargs.items():
            if hasattr(sub, key):
                setattr(sub, key, value)
        self._subs[str(chat_id)] = sub
        self.save()
        return sub

    def all(self) -> list[tuple[int, Subscriber]]:
        return [(int(cid), s) for cid, s in self._subs.items()]
