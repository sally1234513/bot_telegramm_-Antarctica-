"""Важные даты: праздники, дни рождения, годовщины.

Файл dates.json создаётся автоматически с датами по умолчанию
и может редактироваться вручную (можно добавлять свои даты).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date

from config import DATES_FILE

# За сколько дней начинать упоминать дату в ежедневных сообщениях
UPCOMING_WINDOW_DAYS = 14


@dataclass
class ImportantDate:
    name: str                 # как показывать в /dates
    month: int                # 1..12
    day: int                  # 1..31
    kind: str = "holiday"     # holiday | birthday | anniversary
    year: int | None = None   # год события: для возраста и стажа
    congrats: str = ""        # шаблон поздравления в день даты
    countdown_label: str = "" # как называть в отсчёте ("Нового года")

    def occurrence(self, year: int) -> date:
        return date(year, self.month, self.day)

    def next_occurrence(self, today: date) -> date:
        occ = self.occurrence(today.year)
        return occ if occ >= today else self.occurrence(today.year + 1)


DEFAULT_DATES: list[ImportantDate] = [
    ImportantDate(
        name="Новый год", month=1, day=1, kind="holiday",
        countdown_label="Нового года",
        congrats=(
            "🎄 <b>С НОВЫМ ГОДОМ, {name}!</b>\n"
            "Пусть этот год станет нашим лучшим годом 🥂✨"
        ),
    ),
    ImportantDate(
        name="Мой день рождения", month=2, day=10, kind="birthday", year=2007,
        countdown_label="моего дня рождения",
        congrats=(
            "🎂 Сегодня <b>мой день рождения</b> — мне сегодня {age}, "
            "а лучший подарок для меня это ты, {name} 💝"
        ),
    ),
    ImportantDate(
        name="День влюблённых", month=2, day=14, kind="holiday",
        countdown_label="Дня влюблённых",
        congrats=(
            "💘 <b>С Днём влюблённых, {name}!</b>\n"
            "Люблю тебя не только сегодня — а каждый день 💕"
        ),
    ),
    ImportantDate(
        name="8 Марта", month=3, day=8, kind="holiday",
        countdown_label="8 Марта",
        congrats=(
            "🌷 <b>С 8 Марта, {name}!</b>\n"
            "Пусть цветы, комплименты и радость окружают тебя круглый год 🌸"
        ),
    ),
    ImportantDate(
        name="Твой день рождения", month=4, day=8, kind="birthday", year=2008,
        countdown_label="твоего дня рождения",
        congrats=(
            "🎂 <b>С ДНЁМ РОЖДЕНИЯ, {name}!</b>\n"
            "Тебе сегодня {age} — и ты каждый год всё прекраснее 🎉💖"
        ),
    ),
    ImportantDate(
        name="Наше знакомство", month=11, day=21, kind="anniversary", year=2025,
        countdown_label="нашей годовщины",
        congrats=(
            "💞 <b>Годовщина нашего знакомства!</b>\n"
            "Уже {days_text} с тех пор, как мы вместе — и это только начало 🥰"
        ),
    ),
]

_FIELDS = {f for f in ImportantDate.__dataclass_fields__}


def save_dates(dates: list[ImportantDate]) -> None:
    DATES_FILE.write_text(
        json.dumps({"dates": [asdict(d) for d in dates]},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_dates() -> list[ImportantDate]:
    if not DATES_FILE.exists():
        save_dates(DEFAULT_DATES)
        return [ImportantDate(**asdict(d)) for d in DEFAULT_DATES]
    try:
        raw = json.loads(DATES_FILE.read_text(encoding="utf-8"))
        items = raw.get("dates", []) if isinstance(raw, dict) else raw
        return [
            ImportantDate(**{k: v for k, v in item.items() if k in _FIELDS})
            for item in items
        ]
    except Exception:
        return [ImportantDate(**asdict(d)) for d in DEFAULT_DATES]


def plural_days(n: int) -> str:
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return "день"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "дня"
    return "дней"


def plural_years(n: int) -> str:
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return "год"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "года"
    return "лет"


def today_events(dates: list[ImportantDate], today: date) -> list[ImportantDate]:
    """Даты, выпадающие на сегодня."""
    return [ev for ev in dates if ev.occurrence(today.year) == today]


def upcoming_events(
    dates: list[ImportantDate], today: date,
    window: int | None = UPCOMING_WINDOW_DAYS,
) -> list[tuple[ImportantDate, int]]:
    """(дата, сколько дней осталось), отсортировано по близости.

    window=None — все даты; days==0 означает «сегодня».
    """
    out = []
    for ev in dates:
        days = (ev.next_occurrence(today) - today).days
        if window is None or days <= window:
            out.append((ev, days))
    out.sort(key=lambda t: (t[1], t[0].month, t[0].day))
    return out


def meeting_date(dates: list[ImportantDate]) -> ImportantDate | None:
    """Первая дата-годовщина (знакомство) с указанным годом."""
    return next(
        (ev for ev in dates if ev.kind == "anniversary" and ev.year), None
    )


def days_together(ev: ImportantDate, today: date) -> int:
    return (today - date(ev.year, ev.month, ev.day)).days


class _SafeFormat(dict):
    """Не падает на неизвестных плейсхолдерах в шаблоне поздравления."""
    def __missing__(self, key: str) -> str:
        return ""


def format_congrats(ev: ImportantDate, display_name: str, today: date) -> str:
    if not ev.congrats:
        return f"🎉 Сегодня особенный день: <b>{ev.name}</b>!"
    import random as _random
    from config import NICKNAMES_HER, NICKNAMES_HIM
    nick = _random.choice(NICKNAMES_HER)
    ctx = _SafeFormat(
        name=display_name,
        nick=nick,
        nick_c=nick.capitalize(),
        him=_random.choice(NICKNAMES_HIM),
    )
    if ev.kind == "birthday" and ev.year:
        age = today.year - ev.year
        ctx["age"] = f"{age} {plural_years(age)}"
    if ev.kind == "anniversary" and ev.year:
        d = days_together(ev, today)
        ctx["days_text"] = f"{d} {plural_days(d)}"
    try:
        return ev.congrats.format_map(ctx)
    except Exception:
        return ev.congrats


def format_countdown_line(ev: ImportantDate, days: int) -> str:
    label = ev.countdown_label or ev.name
    return f"📅 До {label} осталось <b>{days} {plural_days(days)}</b> 💕"
