"""Конфигурация из переменных окружения (.env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


class ConfigError(RuntimeError):
    """Отсутствует или некорректна обязательная настройка."""


def _load_dotenv() -> None:
    """Загружает .env, если установлен python-dotenv; иначе тихо пропускает."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv()


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Не задана обязательная переменная окружения: {name}")
    return value


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on", "да")


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} должно быть целым числом, получено: {raw!r}") from exc


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} должно быть числом, получено: {raw!r}") from exc


def _env_optional_int(name: str) -> int | None:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return None
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} должно быть целым числом, получено: {raw!r}") from exc


def _parse_int_list(raw: str | None) -> list[int]:
    if not raw:
        return []
    result: list[int] = []
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            result.append(int(part))
        except ValueError as exc:
            raise ConfigError(f"Некорректный chat ID: {part!r}") from exc
    return result


@dataclass
class Config:
    telegram_bot_token: str
    remnawave_url: str
    remnawave_token: str
    telegram_chat_id: int | None = None
    telegram_message_thread_id: int | None = None
    report_interval_minutes: int = 5
    alert_on_status_change: bool = True
    allowed_chat_ids: list[int] = field(default_factory=list)
    request_timeout: float = 15.0

    @property
    def report_chat_ids(self) -> list[int]:
        return [self.telegram_chat_id] if self.telegram_chat_id is not None else []


def load_config() -> Config:
    _load_dotenv()

    raw_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    telegram_chat_id: int | None = None
    if raw_chat_id:
        try:
            telegram_chat_id = int(raw_chat_id)
        except ValueError as exc:
            raise ConfigError(f"TELEGRAM_CHAT_ID должно быть целым числом, получено: {raw_chat_id!r}") from exc

    interval = _env_int("REPORT_INTERVAL_MINUTES", 5)
    if interval < 0:
        raise ConfigError("REPORT_INTERVAL_MINUTES не может быть отрицательным (0 = отключить периодику)")

    raw_allowed = os.environ.get("ALLOWED_CHAT_IDS")
    if raw_allowed is None:
        # Не задано: по умолчанию разрешаем только чат для отчётов.
        allowed = [telegram_chat_id] if telegram_chat_id is not None else []
    elif raw_allowed.strip().lower() in ("all", "*"):
        # Явный отказ от ограничений.
        allowed = []
    else:
        # Явный список; пустая строка => без ограничений.
        allowed = _parse_int_list(raw_allowed)

    return Config(
        telegram_bot_token=_required("TELEGRAM_BOT_TOKEN"),
        remnawave_url=_required("REMNAWAVE_URL").rstrip("/"),
        remnawave_token=_required("REMNAWAVE_TOKEN"),
        telegram_chat_id=telegram_chat_id,
        telegram_message_thread_id=_env_optional_int("TELEGRAM_MESSAGE_THREAD_ID"),
        report_interval_minutes=interval,
        alert_on_status_change=_env_bool("ALERT_ON_STATUS_CHANGE", True),
        allowed_chat_ids=allowed,
        request_timeout=_env_float("REQUEST_TIMEOUT", 15.0),
    )
