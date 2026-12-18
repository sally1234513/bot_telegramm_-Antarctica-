"""Виртуальная роза: стадии роста, цвета, статус.

Полина выбирает, с какого дня растить: с первого дня бота
или с даты знакомства. Роза меняется каждый день, а цвет — каждые 7 дней.
"""
from __future__ import annotations

import random
from datetime import date

from config import HER_NAME_GEN, NICKNAMES_HER
from important_dates import plural_days

# (название, эмодзи) — меняются каждые 7 дней
COLORS = [
    ("алая", "🌹"),
    ("розовая", "🌸"),
    ("жёлтая", "🌻"),
    ("белая", "🌼"),
    ("оранжевая", "🌺"),
]

# (минимальный возраст в днях, название стадии, эмодзи)
STAGES = [
    (0, "Семечко", "🌱"),
    (2, "Росток", "🌿"),
    (5, "Стебель", "🌿"),
    (10, "Бутон", "🌷"),
    (20, "Раскрывается", "🌸"),
    (30, "Цветёт", "🌹"),
]

ORIGIN_LABELS = {
    "meeting": "дата нашего знакомства 💞",
    "bot": "первый день бота 🤖",
}

WARM_LINES = [
    "Обнимаю тебя, {nick} 🤗",
    "Люблю тебя, {nick} 💗",
    "Эта роза только твоя, {nick} 🌹",
    "Она растёт вместе с нами 🌱",
    "Смотри, как она растёт — как и наша любовь 💕",
]


def stage_for(days: int) -> int:
    idx = 0
    for i, (threshold, _, _) in enumerate(STAGES):
        if days >= threshold:
            idx = i
    return idx


def color_for(days: int) -> tuple[str, str]:
    """Цвет розы на сегодня (меняется каждые 7 дней)."""
    return COLORS[(days // 7) % len(COLORS)]


def _bar(days: int) -> str:
    pct = min(days * 100 // 30, 100)
    filled = round(pct / 10)
    return f"[{'█' * filled}{'░' * (10 - filled)}] {pct}%"


def _art(days: int, flower: str) -> str:
    if days < 2:
        return "     🌱\n─────┴─────"
    if days < 5:
        return "     🌿\n     │\n─────┴─────"
    if days < 10:
        return "    🌿\n     │\n  🌿─┤\n─────┴─────"
    if days < 20:
        return "   🌷\n     │\n  🌿─┤\n─────┴─────"
    if days < 30:
        return f"   {flower}✿\n     │\n  🌿─┤\n─────┴─────"
    return f"  {flower}✿❀\n     │\n  🌿─┤\n─────┴─────"


def compose_rose(start: date, today: date, origin: str = "") -> str:
    """Полный статус розы для сообщения."""
    days = max((today - start).days, 0)
    stage_idx = stage_for(days)
    stage_name, stage_emoji = STAGES[stage_idx][1], STAGES[stage_idx][2]
    color_name, flower = color_for(days)
    if stage_idx >= 4:
        stage_emoji = flower  # уже раскрылся — показываем цвет недели
    origin_label = ORIGIN_LABELS.get(origin, "день, когда ты выбрала розу")
    warm = random.choice(WARM_LINES).format(nick=random.choice(NICKNAMES_HER))

    lines = [f"🌹 Роза для {HER_NAME_GEN}", ""]
    lines.append(f"<pre>{_art(days, flower)}</pre>")
    lines.append("")
    lines.append(f"Стадия: <b>{stage_name}</b> {stage_emoji}")
    if stage_idx >= 4:
        lines.append(f"Цвет: <b>{color_name}</b> {flower}")
    else:
        lines.append("Цвет: пока не раскрылся (появится на 20-й день)")
    lines.append(f"Рост: <code>{_bar(days)}</code>")
    lines.append(f"Дней роста: <b>{days}</b>")
    lines.append(
        f"Посажена: {start.strftime('%d.%m.%Y')} — {origin_label}"
    )

    if stage_idx < len(STAGES) - 1:
        next_at = STAGES[stage_idx + 1][0]
        left = next_at - days
        lines.append(
            f"Следующая стадия: <b>{STAGES[stage_idx + 1][1]}</b> "
            f"через {left} {plural_days(left)}"
        )
    if stage_idx >= 4:
        until = 7 - (days % 7)
        next_color = COLORS[((days // 7) + 1) % len(COLORS)]
        lines.append(
            f"Цвет меняется каждые 7 дней. Следующий: "
            f"<b>{next_color[0]}</b> {next_color[1]} через {until} {plural_days(until)}"
        )

    lines.append("")
    lines.append(warm)
    return "\n".join(lines)


def status_line(start: date, today: date, origin: str = "") -> str:
    """Короткая строка для ежедневного сообщения."""
    days = max((today - start).days, 0)
    stage_idx = stage_for(days)
    stage_name = STAGES[stage_idx][1].lower()
    if stage_idx >= 4:
        color_name, flower = color_for(days)
        return (
            f"🌹 Роза: {stage_name} ({color_name} {flower}) — "
            f"{days} {plural_days(days)} роста"
        )
    return f"🌹 Роза: {stage_name} — {days} {plural_days(days)} роста"
