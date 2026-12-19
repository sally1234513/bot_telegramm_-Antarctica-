"""Бот-комплиментатор: ежедневные тёплые сообщения для любимой девушки.

Запуск:  python main.py
Помощь:  команда /help внутри Telegram.
"""
import asyncio
import html
import logging
from datetime import date, datetime, timedelta, time as dtime

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramNetworkError
from aiogram.filters import Command, CommandStart
from aiogram.types import (BotCommand, BufferedInputFile, CallbackQuery,
                           InlineKeyboardButton, InlineKeyboardMarkup,
                           InputMediaPhoto, KeyboardButton, Message,
                           ReplyKeyboardMarkup)

import config
import messages
import rose
from important_dates import (days_together, load_dates, meeting_date,
                             plural_days, upcoming_events)
from storage import Storage, normalize_time, parse_date

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bot")

dp = Dispatcher()
storage = Storage()

# Кто ждёт от бота ввод времени (вместо полного FSM — проще и надёжно)
awaiting_time: set[int] = set()
awaiting_date: set[int] = set()
awaiting_forward: set[int] = set()  # админ пишет сообщение для неё


def is_admin(chat_id: int) -> bool:
    if config.ADMIN_ID is not None:
        return chat_id == config.ADMIN_ID
    return storage.admin_id == chat_id


def main_keyboard(chat_id: int) -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text="💌 Комплимент сейчас")]]
    if is_admin(chat_id):
        rows.append([KeyboardButton(text="💌 Отправить сообщение ей")])
    rows.append([KeyboardButton(text="🌹 Роза")])
    rows.append([KeyboardButton(text="🗓 Даты"), KeyboardButton(text="📅 Мой статус")])
    rows.append([KeyboardButton(text="⏰ Время")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


async def deliver(bot, sender_id: int, text: str | None = None,
                  source: Message | None = None) -> int:
    """Отправить всем подписчицам (кроме отправителя). Число получателей."""
    count = 0
    for chat_id, sub in storage.all():
        if chat_id == sender_id:
            continue
        if not sub.subscribed:
            continue
        try:
            if source is not None:
                await source.copy_to(chat_id)
            else:
                await bot.send_message(chat_id, text)
            count += 1
        except Exception as exc:
            log.warning("Не удалось доставить %s: %s", chat_id, exc)
    return count


def get_tz():
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(config.TIMEZONE)
    except Exception:
        log.warning("Часовой пояс %s недоступен, используем UTC", config.TIMEZONE)
        return ZoneInfo("UTC")


def esc(text: str) -> str:
    return html.escape(text or "")


# --------------------------------------------------------------------------- #
#  Команды
# --------------------------------------------------------------------------- #

@dp.message(CommandStart())
async def cmd_start(message: Message):
    name = message.from_user.first_name or ""
    sub = storage.upsert(message.chat.id, name=name, subscribed=True)
    if storage.admin_id is None and config.ADMIN_ID is None:
        storage.set_admin(message.chat.id)
    tz_time = sub.time
    text = (
        f"Привет, {esc(config.HER_NAME)}! 💕\n\n"
        f"Я — {esc(config.HIS_NAME)}, только в цифровом виде 🤖 "
        "Каждый день я буду присылать тебе комплимент, стих или признание в любви.\n\n"
        f"⏰ Время по умолчанию: <b>{tz_time}</b> (изменить: /time 09:00)\n"
        "🗓 Все важные даты: /dates\n"
        "📅 Отсчёт до своей даты: /countdown 31.12.2026\n\n"
        "Просто напиши /help — и я расскажу, что умею 😊"
    )
    if is_admin(message.chat.id):
        text += (
            "\n\n💌 <b>Для тебя:</b> нажми «Отправить сообщение ей» "
            "или напиши <code>/msg текст</code> — и я сразу передам ей."
        )
    await message.answer(text, reply_markup=main_keyboard(message.chat.id))


@dp.message(Command("help"))
async def cmd_help(message: Message):
    text = messages.HELP_TEXT
    if is_admin(message.chat.id):
        text += (
            "\n💌 /msg текст — передать сообщение ей\n"
            "/cancel — отменить отправку"
        )
    await message.answer(text)


@dp.message(Command("stop"))
async def cmd_stop(message: Message):
    storage.upsert(message.chat.id, subscribed=False)
    await message.answer(
        "Хорошо, отписываюсь 😢 Но /start вернёт меня в любой момент 💞"
    )


@dp.message(Command("now"))
async def cmd_now(message: Message):
    sub = storage.upsert(message.chat.id, name=message.from_user.first_name or "")
    text, last_pick = messages.compose_now(sub.last_pick)
    sub.last_pick = last_pick
    storage.save()
    await message.answer(text)


@dp.message(Command("status"))
async def cmd_status(message: Message):
    await send_status(message)


@dp.message(F.text == "📅 Мой статус")
async def btn_status(message: Message):
    awaiting_time.discard(message.chat.id)
    awaiting_date.discard(message.chat.id)
    awaiting_forward.discard(message.chat.id)
    await send_status(message)


async def send_status(message: Message):
    sub = storage.get(message.chat.id)
    if not sub or not sub.subscribed:
        await message.answer("Ты пока не подписан(а). Напиши /start 💕")
        return
    tz = get_tz()
    now = datetime.now(tz)
    hh, mm = map(int, sub.time.split(":"))
    due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if now >= due:
        due += timedelta(days=1)
    lines = [
        "📋 <b>Твой статус:</b>",
        f"⏰ Ежедневное время: <b>{sub.time}</b>",
        f"📨 Следующее сообщение: <b>{due.strftime('%d.%m %H:%M')}</b>",
    ]
    meeting = meeting_date(load_dates())
    if meeting and meeting.year:
        d = days_together(meeting, now.date())
        lines.append(
            f"💞 Мы вместе уже <b>{d} {plural_days(d)}</b>"
        )
    if sub.countdown_date:
        days = (sub.countdown_date - now.date()).days
        if days > 0:
            lines.append(f"📅 Отсчёт до {sub.countdown_date.strftime('%d.%m.%Y')}: <b>{days} дней</b> 💕")
        elif days == 0:
            lines.append("🎉 <b>Сегодня особенный день!</b>")
        else:
            lines.append(f"📅 Дата {sub.countdown_date.strftime('%d.%m.%Y')} уже прошла 🥰")
    await message.answer("\n".join(lines))


@dp.message(Command("time"))
async def cmd_time(message: Message, command=None):
    args = (message.text or "").split(maxsplit=1)
    if len(args) == 2:
        new_time = normalize_time(args[1])
        if new_time:
            storage.upsert(message.chat.id, time=new_time)
            await message.answer(f"✅ Принято! Каждый день в <b>{new_time}</b> жди тёплые слова ⏰")
            return
    awaiting_time.add(message.chat.id)
    await message.answer(
        "Пришли время в формате <b>ЧЧ:ММ</b>, например <code>09:00</code>\n"
        "(или отправь /time 09:00 сразу)"
    )


@dp.message(F.text == "⏰ Время")
async def btn_time(message: Message):
    awaiting_time.add(message.chat.id)
    awaiting_forward.discard(message.chat.id)
    await message.answer("Пришли время в формате <b>ЧЧ:ММ</b>, например <code>09:00</code> ⏰")


@dp.message(Command("countdown"))
async def cmd_countdown(message: Message):
    args = (message.text or "").split(maxsplit=1)
    if len(args) == 2 and args[1].strip().lower() in ("clear", "сброс", "отмена"):
        storage.upsert(message.chat.id, countdown=None)
        await message.answer("❌ Отсчёт сброшен.")
        return
    if len(args) == 2:
        d = parse_date(args[1])
        if d:
            storage.upsert(message.chat.id, countdown=d.isoformat())
            days = (d - datetime.now(get_tz()).date()).days
            extra = f" — осталось <b>{days}</b> дней 💕" if days > 0 else ""
            await message.answer(
                f"📅 Записала! Отсчёт до <b>{d.strftime('%d.%m.%Y')}</b>{extra} "
                "буду упоминать в ежедневных сообщениях."
            )
            return
    awaiting_date.add(message.chat.id)
    await message.answer(
        "Пришли дату в формате <b>ДД.ММ.ГГГГ</b>, например <code>31.12.2026</code>\n"
        "(сбросить: /countdown clear)"
    )


@dp.message(Command("dates"))
async def cmd_dates(message: Message):
    await send_dates(message)


@dp.message(F.text == "🗓 Даты")
async def btn_dates(message: Message):
    awaiting_time.discard(message.chat.id)
    awaiting_date.discard(message.chat.id)
    awaiting_forward.discard(message.chat.id)
    await send_dates(message)


async def send_dates(message: Message):
    today = datetime.now(get_tz()).date()
    dates = load_dates()
    if not dates:
        await message.answer("Пока нет важных дат 😌")
        return
    lines = ["🗓 <b>Важные даты:</b>", ""]
    for ev, days in upcoming_events(dates, today, window=None):
        if days == 0:
            mark = "— <b>сегодня! 🎉</b>"
        elif days == 1:
            mark = "— <b>завтра!</b>"
        else:
            mark = f"— через {days} {plural_days(days)}"
        extra = ""
        if ev.kind == "birthday" and ev.year:
            age = ev.next_occurrence(today).year - ev.year
            extra = f" (исполнится {age})"
        lines.append(
            f"• {ev.day:02d}.{ev.month:02d} — {ev.name} {mark}{extra}"
        )
    await message.answer("\n".join(lines))


# --------------------------------------------------------------------------- #
#  Виртуальная роза
# --------------------------------------------------------------------------- #

async def show_rose(message: Message):
    sub = storage.get(message.chat.id)
    today = datetime.now(get_tz()).date()
    if sub and sub.rose_start:
        try:
            start = date.fromisoformat(sub.rose_start)
        except ValueError:
            start = None
        if start:
            await send_rose(message, start, today, sub.rose_origin or "")
            return
    # ещё не посажена — предлагаем выбрать день
    launch = date.fromisoformat(storage.bot_launch)
    buttons = [[
        InlineKeyboardButton(
            text=f"🌱 С первого дня бота ({launch.strftime('%d.%m.%Y')})",
            callback_data="rose:bot",
        )
    ]]
    meeting = meeting_date(load_dates())
    if meeting and meeting.year:
        d = date(meeting.year, meeting.month, meeting.day)
        buttons.append([
            InlineKeyboardButton(
                text=f"💞 С даты знакомства ({d.strftime('%d.%m.%Y')})",
                callback_data="rose:meeting",
            )
        ])
    await message.answer(
        "🌹 Пока роза не посажена. Выбери, с какого дня её растить:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )


async def send_rose(target: Message, start: date, today: date, origin: str):
    """Отправить розу: фото + подпись (или текст, если фото нет)."""
    text = rose.compose_rose(start, today, origin)
    photo = rose.photo_for(start, today)
    if photo:
        img = BufferedInputFile(photo.read_bytes(), filename=photo.name)
        await target.answer_photo(img, caption=text)
    else:
        await target.answer(text)


@dp.message(Command("rose"))
async def cmd_rose(message: Message):
    awaiting_forward.discard(message.chat.id)
    awaiting_time.discard(message.chat.id)
    awaiting_date.discard(message.chat.id)
    await show_rose(message)


@dp.message(F.text == "🌹 Роза")
async def btn_rose(message: Message):
    awaiting_forward.discard(message.chat.id)
    awaiting_time.discard(message.chat.id)
    awaiting_date.discard(message.chat.id)
    await show_rose(message)


@dp.callback_query(F.data.startswith("rose:"))
async def cb_rose(callback: CallbackQuery):
    kind = (callback.data or "").split(":", 1)[1]
    today = datetime.now(get_tz()).date()
    origin = "bot"
    start = date.fromisoformat(storage.bot_launch)
    if kind == "meeting":
        meeting = meeting_date(load_dates())
        if meeting and meeting.year:
            start = date(meeting.year, meeting.month, meeting.day)
            origin = "meeting"
    storage.upsert(
        callback.message.chat.id if callback.message else callback.from_user.id,
        rose_start=start.isoformat(),
        rose_origin=origin,
    )
    text = rose.compose_rose(start, today, origin)
    await callback.answer("Посадила! 🌱")
    if callback.message:
        photo = rose.photo_for(start, today)
        delivered = False
        if photo:
            try:
                img = BufferedInputFile(photo.read_bytes(), filename=photo.name)
                await callback.message.edit_media(
                    InputMediaPhoto(media=img, caption=text, parse_mode="HTML")
                )
                delivered = True
            except Exception:
                delivered = False
        if not delivered:
            try:
                await callback.message.edit_text(text, reply_markup=None)
            except Exception:
                await callback.message.answer(text)


# --------------------------------------------------------------------------- #
#  Админ: передать своё сообщение ей
# --------------------------------------------------------------------------- #

@dp.message(Command("msg"))
async def cmd_msg(message: Message):
    if not is_admin(message.chat.id):
        await message.answer("Эта команда только для админа 😉")
        return
    args = (message.text or "").split(maxsplit=1)
    if len(args) < 2 or not args[1].strip():
        awaiting_forward.add(message.chat.id)
        awaiting_time.discard(message.chat.id)
        awaiting_date.discard(message.chat.id)
        await message.answer(
            "Напиши сообщение следующим сообщением — я передам ей 💌\n"
            "Или сразу: <code>/msg текст</code>"
        )
        return
    n = await deliver(message.bot, message.chat.id, text=args[1].strip())
    await message.answer("Отправлено ✅" if n else "Никто не подписан 😢")


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message):
    awaiting_forward.discard(message.chat.id)
    awaiting_time.discard(message.chat.id)
    awaiting_date.discard(message.chat.id)
    await message.answer("Отменено 👌")


@dp.message(Command("myid"))
async def cmd_myid(message: Message):
    uid = message.from_user.id if message.from_user else message.chat.id
    await message.answer(
        f"Твой Telegram ID: <code>{uid}</code>\n"
        "Можно вписать его в ADMIN_ID в файле .env"
    )


@dp.message(F.text == "💌 Отправить сообщение ей")
async def btn_forward(message: Message):
    if not is_admin(message.chat.id):
        await message.answer("Это только для Егора 😉")
        return
    awaiting_forward.add(message.chat.id)
    awaiting_time.discard(message.chat.id)
    awaiting_date.discard(message.chat.id)
    await message.answer(
        "Жду сообщение — напиши или перешли что угодно (текст, фото, стикер), "
        "и я сразу передам ей 💌\nОтмена: /cancel"
    )


# --------------------------------------------------------------------------- #
#  Текстовые сообщения (ответы на кнопки и «ожидание» ввода)
# --------------------------------------------------------------------------- #

@dp.message(F.text == "💌 Комплимент сейчас")
async def btn_now(message: Message):
    awaiting_time.discard(message.chat.id)
    awaiting_date.discard(message.chat.id)
    awaiting_forward.discard(message.chat.id)
    await cmd_now(message)


@dp.message(F.text)
async def any_text(message: Message):
    chat_id = message.chat.id
    text = (message.text or "").strip()

    # админ пишет сообщение для неё — пересылаем как есть
    if chat_id in awaiting_forward and is_admin(chat_id):
        awaiting_forward.discard(chat_id)
        n = await deliver(message.bot, message.chat.id, source=message)
        await message.answer(
            f"Отправлено ✅" if n else "Никто не подписан 😢"
        )
        return
    awaiting_forward.discard(chat_id)

    if chat_id in awaiting_time:
        awaiting_time.discard(chat_id)
        new_time = normalize_time(text)
        if new_time:
            storage.upsert(chat_id, time=new_time)
            await message.answer(f"✅ Каждый день в <b>{new_time}</b> жди тёплые слова ⏰")
        else:
            await message.answer("❌ Не поняла формат. Нужно так: <code>09:00</code>")
        return

    if chat_id in awaiting_date:
        awaiting_date.discard(chat_id)
        d = parse_date(text)
        if d:
            storage.upsert(chat_id, countdown=d.isoformat())
            days = (d - datetime.now(get_tz()).date()).days
            extra = f" — осталось <b>{days}</b> дней 💕" if days > 0 else ""
            await message.answer(f"📅 Записала! Отсчёт до <b>{d.strftime('%d.%m.%Y')}</b>{extra}.")
        else:
            await message.answer("❌ Не поняла дату. Нужно так: <code>31.12.2026</code>")


# --------------------------------------------------------------------------- #
#  Планировщик: раз в 20 секунд проверяем, кому пора писать
# --------------------------------------------------------------------------- #

async def scheduler_loop(bot: Bot):
    tz = get_tz()
    while True:
        try:
            now = datetime.now(tz)
            today = now.date().isoformat()
            for chat_id, sub in storage.all():
                if not sub.subscribed:
                    continue
                hh, mm = map(int, sub.time.split(":"))
                due = datetime.combine(now.date(), dtime(hh, mm), tzinfo=tz)
                window_end = due + timedelta(hours=config.CATCH_UP_WINDOW_HOURS)
                if sub.last_sent == today or now < due or now > window_end:
                    continue
                rose_line = None
                if sub.rose_start:
                    try:
                        rose_line = rose.status_line(
                            date.fromisoformat(sub.rose_start),
                            now.date(),
                            sub.rose_origin or "",
                        )
                    except ValueError:
                        pass
                text, last_pick = messages.compose_daily(
                    now.timetuple().tm_yday, sub.last_pick,
                    sub.countdown_date, today=now.date(), rose_line=rose_line,
                )
                try:
                    await bot.send_message(chat_id, text)
                except Exception as exc:
                    log.warning("Не удалось отправить %s: %s", chat_id, exc)
                    continue
                sub.last_sent = today
                sub.last_pick = last_pick
                storage.save()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Ошибка планировщика")
        await asyncio.sleep(20)


# --------------------------------------------------------------------------- #
#  Точка входа
# --------------------------------------------------------------------------- #

def net_error_help(e: Exception) -> str:
    """Дружелюбная подсказка, если Telegram недоступен по сети."""
    if config.PROXY:
        proxy_line = f"Прокси задан в .env: {config.PROXY} — проверь, что он запущен."
    else:
        proxy_line = (
            "Если сеть блокирует Telegram — включи VPN или добавь в .env строку:\n"
            "  PROXY=http://127.0.0.1:7890   (порт своего прокси, например Clash)"
        )
    return (
        "Не удалось связаться с Telegram (api.telegram.org).\n"
        f"Причина: {type(e).__name__}: {e}\n\n"
        "Проверь по порядку:\n"
        " 1) интернет есть — открой любой сайт в браузере;\n"
        " 2) открой https://api.telegram.org в браузере — должен появиться JSON;\n"
        " 3) в PowerShell выполни:\n"
        "       Test-NetConnection api.telegram.org -Port 443\n"
        "    TcpTestSucceeded = False значит соединение блокируется.\n"
        f" {proxy_line}"
    )


async def main():
    if not config.BOT_TOKEN:
        p = config.ENV_PATH
        if not p.exists():
            raise SystemExit(
                f"Файл .env не найден: {p}\n"
                "Создай его рядом с config.py (шаблон — .env.example)."
            )
        size = p.stat().st_size
        raise SystemExit(
            f"Файл .env найден ({size} байт), но BOT_TOKEN пуст или не прочитан.\n"
            "Проверь:\n"
            " 1) файл сохранён — открой вкладку .env и нажми Ctrl+S;\n"
            "  2) первая строка ровно: BOT_TOKEN=9079697764:AA...\n"
            "  3) .env лежит рядом с config.py (не в другой папке)."
        )
    session = AiohttpSession(proxy=config.PROXY) if config.PROXY else None
    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        session=session,
    )
    try:
        await bot.set_my_commands([
            BotCommand(command="now", description="💌 Комплимент прямо сейчас"),
            BotCommand(command="time", description="⏰ Время ежедневного сообщения"),
            BotCommand(command="countdown", description="📅 Отсчёт до своей даты"),
            BotCommand(command="dates", description="🗓 Важные даты"),
            BotCommand(command="rose", description="🌹 Моя виртуальная роза"),
            BotCommand(command="status", description="📋 Твой статус"),
            BotCommand(command="help", description="Помощь"),
            BotCommand(command="myid", description="Мой Telegram ID"),
            BotCommand(command="stop", description="Отписаться"),
        ])
    except TelegramNetworkError as e:
        await bot.session.close()
        raise SystemExit(net_error_help(e))
    asyncio.create_task(scheduler_loop(bot))
    log.info("Бот запущен (tz=%s, default time=%s, proxy=%s)",
             config.TIMEZONE, config.DEFAULT_TIME, config.PROXY or "нет")
    try:
        await dp.start_polling(bot)
    except TelegramNetworkError as e:
        raise SystemExit(net_error_help(e))
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Останавливаюсь...")
