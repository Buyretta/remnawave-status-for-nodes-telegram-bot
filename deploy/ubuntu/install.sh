#!/usr/bin/env bash
# Установка Remnawave Telegram-бота на Ubuntu Server 26.04 (и совместимых с systemd).
# Запуск из любой директории после копирования проекта на сервер:
#   sudo bash /path/to/remnawave-tg-bot/deploy/ubuntu/install.sh
# Переменные: APP_DIR, APP_USER, PYTHON_BIN, SYSTEMD_UNIT_NAME.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/remnawave-tg-bot}"
APP_DIR="${APP_DIR%/}"
APP_USER="${APP_USER:-remnawave}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
SYSTEMD_UNIT_NAME="${SYSTEMD_UNIT_NAME:-remnawave-tg-bot.service}"

# Корень проекта = ../.. от этого скрипта.
PROJECT_SOURCE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

if [[ "${EUID:-$(id -u)}" -eq 0 ]]; then
  SUDO=()
else
  if ! command -v sudo >/dev/null 2>&1; then
    echo "Нужен root или sudo." >&2
    exit 1
  fi
  SUDO=(sudo)
fi

echo "==> Устанавливаю системные пакеты"
"${SUDO[@]}" apt-get update
"${SUDO[@]}" apt-get install -y python3 python3-venv python3-pip ca-certificates

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Не найден $PYTHON_BIN после установки python3." >&2
  exit 1
fi

echo "==> Создаю пользователя $APP_USER"
if ! id "$APP_USER" >/dev/null 2>&1; then
  "${SUDO[@]}" adduser --system --group --no-create-home \
    --home "$APP_DIR" --shell /usr/sbin/nologin "$APP_USER"
fi

echo "==> Копирую проект в $APP_DIR"
"${SUDO[@]}" mkdir -p "$APP_DIR"
if [[ "$PROJECT_SOURCE" != "$APP_DIR" ]]; then
  # Не переносим виртуальное окружение, кэши и локальный .env с другой машины.
  "${SUDO[@]}" cp -a "$PROJECT_SOURCE"/. "$APP_DIR"/
  "${SUDO[@]}" rm -rf "$APP_DIR/.venv" "$APP_DIR/__pycache__" \
    "$APP_DIR/tests/__pycache__" "$APP_DIR/.env"
fi
"${SUDO[@]}" chown -R "$APP_USER":"$APP_USER" "$APP_DIR"

echo "==> Создаю venv и ставлю зависимости"
# На Ubuntu для `python3 -m venv` нужен пакет python3-venv.
"${SUDO[@]}" su -s /bin/bash -c \
  "cd '$APP_DIR' && '$PYTHON_BIN' -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -r requirements.txt" \
  "$APP_USER"

echo "==> Готовлю .env"
ENV_FILE="$APP_DIR/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  "${SUDO[@]}" cp "$APP_DIR/.env.example" "$ENV_FILE"
  "${SUDO[@]}" chown "$APP_USER":"$APP_USER" "$ENV_FILE"
  "${SUDO[@]}" chmod 600 "$ENV_FILE"
  echo "    создан $ENV_FILE (заполните токены и chat ID)"
fi

echo "==> Устанавливаю systemd-юнит"
SERVICE_SRC="$APP_DIR/deploy/systemd/remnawave-tg-bot.service"
SERVICE_DST="/etc/systemd/system/$SYSTEMD_UNIT_NAME"
# Подстраиваем путь/пользователя, если переопределили APP_DIR/APP_USER.
"${SUDO[@]}" sh -c "sed -e 's|/opt/remnawave-tg-bot|$APP_DIR|g' -e 's|^User=remnawave|User=$APP_USER|' -e 's|^Group=remnawave|Group=$APP_USER|' '$SERVICE_SRC' > '$SERVICE_DST'"
"${SUDO[@]}" chmod 644 "$SERVICE_DST"
"${SUDO[@]}" systemctl daemon-reload
"${SUDO[@]}" systemctl enable "$SYSTEMD_UNIT_NAME"

cat <<EOF

Готово.
1) Заполните секреты:
     sudoedit $ENV_FILE
   обязательно: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, REMNAWAVE_URL, REMNAWAVE_TOKEN
   (не забудьте chmod 600 $ENV_FILE)
2) Запустите:
     sudo systemctl start $SYSTEMD_UNIT_NAME
3) Логи:
     journalctl -u $SYSTEMD_UNIT_NAME -f
4) Проверка статуса:
     systemctl status $SYSTEMD_UNIT_NAME
   и командой /status боту в Telegram.
EOF
