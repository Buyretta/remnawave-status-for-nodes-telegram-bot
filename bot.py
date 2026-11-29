"""Telegram-бот статуса VPN-серверов Remnawave.

Команды: /status /nodes /stats /id /help.
Периодическая рассылка статуса + уведомления об изменении статуса нод.
"""
from __future__ import annotations

import functools
import logging
import sys
from typing import Any, Awaitable, Callable

from telegram import Bot, BotCommand, Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import Application, CommandHandler, ContextTypes

from config import Config, ConfigError, load_config
from formatting import (
    HELP_TEXT,
    STATUS_ONLINE,
    chunk_text,
    escape_html,
    format_status_report,
    format_system_stats,
    node_key,
    node_name,
    node_state_key,
    node_status,
)
from remnawave import RemnawaveClient, RemnawaveError

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("remnawave-bot")

BOT_DATA_REMNAWAVE = "remnawave"
BOT_DATA_ALLOWED = "allowed_chat_ids"
BOT_DATA_REPORT_CHAT_IDS = "report_chat_ids"
BOT_DATA_REPORT_MESSAGE_THREAD_ID = "report_message_thread_id"
BOT_DATA_ALERTS = "alert_on_status_change"
BOT_DATA_LAST_STATES = "last_node_states"

Handler = Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]


# --------------------------------------------------------------------------- #
# Telegram helpers
# --------------------------------------------------------------------------- #
async def _reply(update: Update, text: str) -> None:
    message = update.effective_message
    if message is None:
        return
    # Явно отвечаем в тот же topic/message thread. Для обычного чата message_thread_id=None.
    await message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
        message_thread_id=message.message_thread_id,
    )


async def _reply_chunks(update: Update, text: str) -> None:
    message = update.effective_message
    if message is None:
        return
    for chunk in chunk_text(text):
        await message.reply_text(
            chunk,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
            message_thread_id=message.message_thread_id,
        )


async def _send_chunks(
    bot: Bot,
    chat_id: int,
    text: str,
    message_thread_id: int | None = None,
) -> None:
    for chunk in chunk_text(text):
        try:
            await bot.send_message(
                chat_id=chat_id,
                message_thread_id=message_thread_id,
                text=chunk,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
        except TelegramError as exc:
            log.warning(
                "Не удалось отправить сообщение в chat %s thread %s: %s",
                chat_id,
                message_thread_id,
                exc,
            )
            return


async def _broadcast(context: ContextTypes.DEFAULT_TYPE, chat_ids: list[int], text: str) -> None:
    message_thread_id: int | None = context.bot_data.get(BOT_DATA_REPORT_MESSAGE_THREAD_ID)
    for chat_id in chat_ids:
        await _send_chunks(context.bot, chat_id, text, message_thread_id=message_thread_id)


def restricted(func: Handler) -> Handler:
    """Ограничивает команды разрешёнными chat ID (если список непустой)."""

    @functools.wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        if chat is None:
            return
        allowed: set[int] = context.bot_data.get(BOT_DATA_ALLOWED, set())
        if allowed and chat.id not in allowed:
            log.warning("Отклонён доступ из chat %s", chat.id)
            await _reply(update, "⛔ Нет доступа.")
            return
        await func(update, context)

    return wrapper


def _client(context: ContextTypes.DEFAULT_TYPE) -> RemnawaveClient:
    return context.bot_data[BOT_DATA_REMNAWAVE]


# --------------------------------------------------------------------------- #
# Command handlers
# --------------------------------------------------------------------------- #
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply(update, HELP_TEXT)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply(update, HELP_TEXT)


async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    message = update.effective_message
    user = update.effective_user
    message_thread_id = message.message_thread_id if message is not None else None
    is_topic_message = bool(message.is_topic_message) if message is not None else False

    text = f"🆔 chat ID этого чата: <code>{chat.id}</code>"
    text += f"\n🧵 message_thread_id / topic ID: <code>{message_thread_id if message_thread_id is not None else 'нет'}</code>"
    text += f"\n📌 is_topic_message: <code>{str(is_topic_message).lower()}</code>"
    if getattr(chat, "is_forum", None) is not None:
        text += f"\n🗂 is_forum: <code>{str(bool(chat.is_forum)).lower()}</code>"
    if user is not None:
        text += f"\n👤 ваш user ID: <code>{user.id}</code>"
    text += (
        "\n\nДля периодических сообщений в topic задайте:\n"
        f"<code>TELEGRAM_CHAT_ID={chat.id}</code>\n"
        f"<code>TELEGRAM_MESSAGE_THREAD_ID={message_thread_id if message_thread_id is not None else ''}</code>\n"
        f"<code>ALLOWED_CHAT_IDS={chat.id}</code>"
    )
    await _reply(update, text)


async def _send_status(update: Update, context: ContextTypes.DEFAULT_TYPE, title: str) -> None:
    try:
        nodes = await _client(context).get_nodes()
    except RemnawaveError as exc:
        await _reply(update, f"❌ Не удалось получить статус Remnawave:\n<code>{escape_html(exc)}</code>")
        return
    await _reply_chunks(update, format_status_report(nodes, title=title))


@restricted
async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _send_status(update, context, "Статус VPN-серверов Remnawave")


@restricted
async def cmd_nodes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _send_status(update, context, "Список нод Remnawave")


@restricted
async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        stats = await _client(context).get_system_stats()
    except RemnawaveError as exc:
        await _reply(update, f"❌ Не удалось получить статистику Remnawave:\n<code>{escape_html(exc)}</code>")
        return
    # format_system_stats уже ограничивает длину и заворачивает в <pre>; не разбиваем, чтобы не разорвать тег.
    await _reply(update, format_system_stats(stats))


# --------------------------------------------------------------------------- #
# Periodic reporting + status-change alerts
# --------------------------------------------------------------------------- #
def _state_map(nodes: list[dict[str, Any]]) -> dict[str, str]:
    return {node_key(n): node_state_key(n) for n in nodes}


async def periodic_report(context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_ids: list[int] = context.bot_data.get(BOT_DATA_REPORT_CHAT_IDS, [])
    if not chat_ids:
        return

    try:
        nodes = await _client(context).get_nodes()
    except RemnawaveError as exc:
        log.warning("Периодический отчёт: ошибка Remnawave: %s", exc)
        await _broadcast(context, chat_ids, f"⚠️ Не удалось получить статус Remnawave:\n<code>{escape_html(exc)}</code>")
        return

    # Уведомления об изменении статуса (со второго запуска, чтобы не слать при старте).
    previous: dict[str, str] = context.bot_data.get(BOT_DATA_LAST_STATES, {})
    current = _state_map(nodes)
    if context.bot_data.get(BOT_DATA_ALERTS) and previous:
        for node in nodes:
            key = node_key(node)
            old = previous.get(key)
            new = current[key]
            if old is not None and old != new:
                emoji, _ = node_status(node)
                name = escape_html(node_name(node))
                if node_status(node) == STATUS_ONLINE:
                    msg = f"🟢 Нода <b>{name}</b> снова онлайн"
                elif node.get("isDisabled"):
                    msg = f"⚪ Нода <b>{name}</b> отключена"
                else:
                    msg = f"🔴 Нода <b>{name}</b> упала (статус: {escape_html(new)})"
                log.info("Изменение статуса ноды %s: %s -> %s", name, old, new)
                await _broadcast(context, chat_ids, msg)
    context.bot_data[BOT_DATA_LAST_STATES] = current

    await _broadcast(context, chat_ids, format_status_report(nodes, title="Периодический статус VPN-серверов Remnawave"))


# --------------------------------------------------------------------------- #
# Application wiring
# --------------------------------------------------------------------------- #
async def _post_init(application: Application) -> None:
    await application.bot.set_my_commands(
        [
            BotCommand("status", "Текущий статус всех VPN-серверов"),
            BotCommand("nodes", "Список нод"),
            BotCommand("stats", "Системная статистика панели"),
            BotCommand("id", "Показать chat ID и message_thread_id"),
            BotCommand("help", "Справка"),
        ]
    )


def build_application(config: Config) -> Application:
    application = (
        Application.builder()
        .token(config.telegram_bot_token)
        .post_init(_post_init)
        .build()
    )

    application.bot_data[BOT_DATA_REMNAWAVE] = RemnawaveClient(
        base_url=config.remnawave_url,
        token=config.remnawave_token,
        timeout=config.request_timeout,
    )
    application.bot_data[BOT_DATA_ALLOWED] = set(config.allowed_chat_ids)
    application.bot_data[BOT_DATA_REPORT_CHAT_IDS] = list(config.report_chat_ids)
    application.bot_data[BOT_DATA_REPORT_MESSAGE_THREAD_ID] = config.telegram_message_thread_id
    application.bot_data[BOT_DATA_ALERTS] = config.alert_on_status_change
    application.bot_data[BOT_DATA_LAST_STATES] = {}

    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(CommandHandler("help", cmd_help))
    application.add_handler(CommandHandler("id", cmd_id))
    application.add_handler(CommandHandler("status", cmd_status))
    application.add_handler(CommandHandler("nodes", cmd_nodes))
    application.add_handler(CommandHandler("stats", cmd_stats))

    job_queue = application.job_queue
    if (
        config.report_interval_minutes > 0
        and config.report_chat_ids
        and job_queue is not None
    ):
        interval_seconds = config.report_interval_minutes * 60
        job_queue.run_repeating(
            periodic_report,
            interval=interval_seconds,
            first=min(10, interval_seconds),
            name="remnawave-status-report",
        )
        log.info(
            "Периодический отчёт каждые %s мин. в chat %s thread %s",
            config.report_interval_minutes,
            config.report_chat_ids,
            config.telegram_message_thread_id,
        )
    else:
        log.info("Периодический отчёт выключен (REPORT_INTERVAL_MINUTES=0 или не задан TELEGRAM_CHAT_ID).")

    return application


def main() -> int:
    try:
        config = load_config()
    except ConfigError as exc:
        print(f"Ошибка конфигурации: {exc}", file=sys.stderr)
        return 1

    application = build_application(config)
    log.info("Запуск бота. Remnawave: %s", config.remnawave_url)
    application.run_polling(allowed_updates=Update.ALL_TYPES)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
