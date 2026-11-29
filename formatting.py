"""Форматирование статуса Remnawave в HTML-сообщения Telegram.

Модуль не зависит от сторонних пакетов: его можно тестировать отдельно.
"""
from __future__ import annotations

import html
import json
from typing import Any, Iterable

TELEGRAM_MAX_MESSAGE_LENGTH = 4096
# Оставляем запас под теги, чтобы не разрезать HTML-разметку.
_SAFE_CHUNK_LENGTH = 3800

# Эмодзи + человекочитаемая метка статуса ноды (на русском).
STATUS_ONLINE = ("🟢", "онлайн")
STATUS_OFFLINE = ("🔴", "офлайн")
STATUS_CONNECTING = ("🟡", "подключается")
STATUS_DISABLED = ("⚪", "отключён")


def escape_html(value: Any) -> str:
    """Экранирование для Telegram parse_mode=HTML."""
    return html.escape(str(value), quote=False)


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: Any, default: int = 0) -> int:
    result = _to_float(value)
    return default if result is None else int(result)


def human_bytes(num: Any) -> str:
    """Человекочитаемый размер в байтах (B/KB/MB/GB/...)."""
    value = _to_float(num)
    if value is None:
        return "—"
    size = abs(value)
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    index = 0
    while size >= 1024 and index < len(units) - 1:
        size /= 1024
        index += 1
    if index == 0:
        return f"{int(size)} {units[index]}"
    return f"{size:.2f} {units[index]}"


def human_duration(seconds: Any) -> str:
    """Человекочитаемая длительность (дни/часы/минуты/секунды)."""
    total = _to_int(seconds)
    if total < 0:
        total = 0
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days}д")
    if hours:
        parts.append(f"{hours}ч")
    if minutes:
        parts.append(f"{minutes}м")
    if secs or not parts:
        parts.append(f"{secs}с")
    return " ".join(parts)


def node_status(node: dict[str, Any]) -> tuple[str, str]:
    """Возвращает (эмодзи, метка) статуса ноды."""
    if node.get("isDisabled"):
        return STATUS_DISABLED
    if node.get("isConnected"):
        return STATUS_ONLINE
    if node.get("isConnecting"):
        return STATUS_CONNECTING
    return STATUS_OFFLINE


def node_state_key(node: dict[str, Any]) -> str:
    """Строковый ключ статуса для отслеживания изменений."""
    return node_status(node)[1]


def node_key(node: dict[str, Any]) -> str:
    """Стабильный идентификатор ноды."""
    return str(node.get("uuid") or node.get("id") or node.get("name") or id(node))


def node_name(node: dict[str, Any]) -> str:
    return str(node.get("name") or node.get("uuid") or node.get("id") or "без имени")


def format_node_line(node: dict[str, Any]) -> str:
    """Одна строка статуса ноды в HTML."""
    emoji, label = node_status(node)
    name = escape_html(node_name(node))

    details: list[str] = []
    country = node.get("countryCode") or node.get("country")
    if country:
        details.append(f"🌍 {escape_html(country)}")
    address = node.get("address")
    port = node.get("port")
    if address:
        addr = escape_html(address)
        if port:
            addr = f"{addr}:{escape_html(port)}"
        details.append(f"📡 {addr}")
    online = _to_int(node.get("usersOnline"))
    details.append(f"👥 {online}")
    used = node.get("trafficUsedBytes")
    limit = _to_float(node.get("trafficLimitBytes"))
    traffic = human_bytes(used)
    if limit and limit > 0:
        traffic = f"{traffic}/{human_bytes(limit)}"
    details.append(f"📊 {traffic}")
    if node.get("xrayUptime") is not None and node_status(node) == STATUS_ONLINE:
        details.append(f"⏱ {human_duration(node.get('xrayUptime'))}")

    line = f"{emoji} <b>{name}</b> — {label}"
    if details:
        line += "\n   " + " · ".join(details)
    last_message = node.get("lastStatusMessage")
    if last_message and node_status(node) in (STATUS_OFFLINE, STATUS_DISABLED):
        line += f"\n   <i>{escape_html(last_message)}</i>"
    return line


def format_status_report(
    nodes: Iterable[dict[str, Any]],
    title: str = "Статус VPN-серверов Remnawave",
) -> str:
    """Сводка по всем нодам + список."""
    node_list = list(nodes)
    total = len(node_list)
    online = sum(1 for n in node_list if node_status(n) == STATUS_ONLINE)
    offline = sum(1 for n in node_list if node_status(n) == STATUS_OFFLINE)
    connecting = sum(1 for n in node_list if node_status(n) == STATUS_CONNECTING)
    disabled = sum(1 for n in node_list if node_status(n) == STATUS_DISABLED)
    users_online = sum(_to_int(n.get("usersOnline")) for n in node_list)

    header = [f"📊 <b>{escape_html(title)}</b>"]
    header.append(
        f"Нод: <b>{total}</b> · онлайн: <b>{online}</b> · офлайн: <b>{offline}</b>"
        + (f" · подключаются: <b>{connecting}</b>" if connecting else "")
        + (f" · отключены: <b>{disabled}</b>" if disabled else "")
    )
    header.append(f"Пользователей онлайн: <b>{users_online}</b>")

    if not node_list:
        return "\n".join(header) + "\n\nНоды не найдены."

    body = [format_node_line(n) for n in node_list]
    return "\n".join(header) + "\n\n" + "\n".join(body)


def format_system_stats(stats: Any, title: str = "Системная статистика Remnawave") -> str:
    """Полный JSON системной статистики в <pre>.

    Обрезаем содержимое, но сохраняем целостность HTML-тегов и сущностей.
    """
    try:
        rendered = json.dumps(stats, ensure_ascii=False, indent=2, sort_keys=True, default=str)
    except (TypeError, ValueError):
        rendered = str(stats)

    prefix = f"📈 <b>{escape_html(title)}</b>\n<pre>"
    suffix = "</pre>"
    escaped = escape_html(rendered)
    budget = TELEGRAM_MAX_MESSAGE_LENGTH - len(prefix) - len(suffix)
    if len(escaped) > budget:
        escaped = escaped[: max(0, budget - 1)].rstrip() + "…"
        # не оставлять обрезанную HTML-сущность вида &amp;
        amp = escaped.rfind("&")
        if amp != -1 and ";" not in escaped[amp:]:
            escaped = escaped[:amp] + "…"
    return prefix + escaped + suffix


def truncate(text: str, limit: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def chunk_text(text: str, limit: int = _SAFE_CHUNK_LENGTH) -> list[str]:
    """Разбивает длинный текст на куски, стараясь не рвать строки."""
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    current = ""
    for line in text.split("\n"):
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit and current:
            chunks.append(current)
            current = line
        else:
            current = candidate
        while len(current) > limit:
            chunks.append(current[:limit])
            current = current[limit:]
    if current:
        chunks.append(current)
    return chunks


HELP_TEXT = (
    "🤖 <b>Бот статуса VPN-серверов Remnawave</b>\n\n"
    "Команды:\n"
    "/status — текущий статус всех нод\n"
    "/nodes — то же самое, что /status\n"
    "/stats — полная системная статистика панели (JSON)\n"
    "/id — показать chat ID и message_thread_id/topic ID этого чата\n"
    "/help — эта справка\n\n"
    "Бот сам периодически присылает статус (см. REPORT_INTERVAL_MINUTES) "
    "и уведомляет о падении/восстановлении нод."
)
