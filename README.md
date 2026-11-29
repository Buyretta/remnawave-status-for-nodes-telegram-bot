# Telegram-бот статуса VPN-серверов Remnawave

Бот на Python + [`python-telegram-bot`](https://docs.python-telegram-bot.org/) + [`httpx`](https://www.python-httpx.org/),
который показывает статус VPN-нод из панели **[Remnawave](https://docs.rw/)**.

Что умеет:

- **`/status`** (или **`/nodes`**) — текущий статус всех нод: онлайн/офлайн/подключается/отключён,
  страна, адрес, число пользователей онлайн, трафик, uptime, последняя ошибка;
- **`/stats`** — полная системная статистика панели (`GET /api/system/stats`, JSON);
- **`/id`** — показать chat ID, `message_thread_id`/topic ID и `is_topic_message` текущего чата;
- **`/help`**, **`/start`**;
- **периодическая рассылка** статуса в выбранный чат/topic (`REPORT_INTERVAL_MINUTES`, `TELEGRAM_CHAT_ID`, `TELEGRAM_MESSAGE_THREAD_ID`);
- **уведомления об изменении статуса** ноды: упала / снова онлайн / отключена (`ALERT_ON_STATUS_CHANGE`); алерты идут в тот же topic;
- **ограничение доступа** по списку chat ID (`ALLOWED_CHAT_IDS`).

Статус ноды определяется по полям Remnawave `isDisabled`, `isConnected`, `isConnecting`.

## Источники данных (Remnawave API)

- `GET /api/nodes` — список нод и их статус;
- `GET /api/system/stats` — системная статистика;
- авторизация: заголовок `Authorization: Bearer <REMNAWAVE_TOKEN>`;
- базовый URL панели + `/api`. Поддерживаются `https://panel.example.com`, `https://panel.example.com/api`
  и варианты с reverse-proxy-префиксом.

Официальная документация API: https://docs.rw/api/

## Требования

- **Python 3.10+** (проверено на 3.15);
- доступ к панели Remnawave и **API-токен**;
- токен Telegram-бота.

## 1. Создание Telegram-бота

1. В Telegram найдите **@BotFather**, отправьте `/newbot`, следуйте инструкциям.
2. Сохраните выданный токен → `TELEGRAM_BOT_TOKEN`.
3. Узнайте IDs: напишите своему боту `/id`, либо добавьте бота в чат и отправьте `/id`.
   Бот ответит `chat ID`, `message_thread_id / topic ID`, `is_topic_message`, `is_forum` и `user ID`.
   Для группы/канала ID чата обычно отрицательный (`-100...`). Для topic внутри группы с форумом нужен `message_thread_id`.
   `/id` доступен всем; `/status`, `/nodes`, `/stats` — по `ALLOWED_CHAT_IDS`.
4. `TELEGRAM_CHAT_ID` — куда слать периодический статус и уведомления.
   `TELEGRAM_MESSAGE_THREAD_ID` — ID topic/темы внутри этого чата для периодики/алертов; пусто = основной тред.
   Ответы на команды в topic приходят в тот же topic (`message_thread_id`).
5. `ALLOWED_CHAT_IDS` — через запятую, кому разрешены команды `/status`, `/nodes`, `/stats`.
   Если не задано, берётся `TELEGRAM_CHAT_ID`; `/id`, `/help`, `/start` доступны всем.
   Чтобы разрешить всем, `ALLOWED_CHAT_IDS=all` (или явно пустое значение) — не рекомендуется.

## 2. Создание API-токена Remnawave

В панели Remnawave: **Settings → API Tokens** (в новых версиях — раздел Remnawave Settings),
создайте токен. По результатам проверки из открытых гайдов для мониторинга нужен токен **роли `API`**
с правами на **чтение нод** (`nodes:read`) и **системной статистики** (`system`/`system:read`).
Сохраните токен → `REMNAWAVE_TOKEN`. Адрес панели → `REMNAWAVE_URL` (например, `https://panel.example.com`).

> Если `/status` отвечает «нет доступа (401/403)» — проверьте токен и его права/роль.
> Если «эндпоинт не найден (404)» — проверьте `REMNAWAVE_URL` и что панель доступна с сервера бота.

## 3. Установка

# Docker-развёртывание (Ubuntu Server 26.04)

Telegram-бот Remnawave запускается в контейнере. Хост — **Ubuntu Server 26.04** с **Docker Engine** + **Docker Compose plugin**.
Python внутри контейнера не зависит от версии Python на хосте; базовый образ — `python:3.12-slim`.
Контейнер **только читает** Remnawave и ходит в Telegram исходящими HTTPS; **наружу не открывает порты**; **секреты не копируются в образ**.

Файлы:
- **`Dockerfile`**;
- **`docker-compose.yml`**;
- **`.dockerignore`** (не пускает `.env`, `.venv`, `__pycache__`, `.git`, `deploy/`, `docs/`, кэши; `tests` в образ копируются для проверки);
- **`.env.example`** → скопировать в `.env`.

## 1. Docker на Ubuntu 26.04

Нужны Docker Engine + Compose plugin. Проверьте:

```bash
docker --version
docker compose version
sudo systemctl enable --now docker
```

Если Docker ещё не установлен, на Ubuntu используйте официальный Docker Engine (`docker-ce` + `docker-compose-plugin`)
или дистрибутивные пакеты `docker.io` + `docker-compose-v2`, если они доступны в Ubuntu 26.04; не ставьте системный Python-бот отдельно.
Добавить пользователя в группу `docker` (эквивалент root, делайте только доверенным админам) и перелогиниться:

```bash
sudo usermod -aG docker "$USER"
```

## 2. `.env`

На сервер скопируйте **только исходники проекта**, затем:

```bash
cd /opt/remnawave-tg-bot            # или любая директория с проектом
cp .env.example .env
chmod 600 .env
nano .env                           # или sudoedit .env
```

`.env` не должен коммититься и **не попадает в Docker-образ** (`.dockerignore`), он передаётся контейнеру через `env_file`.
Формат `KEY=value`, без `export`, без пробелов вокруг `=`, комментарии `#`, отрицательный chat ID `-100...` допустим.

Обязательные:

```bash
TELEGRAM_BOT_TOKEN=123456789:AA...ваш_токен...
TELEGRAM_CHAT_ID=123456789

REMNAWAVE_URL=https://panel.example.com
REMNAWAVE_TOKEN=ваш_remnawave_api_token
```

Остальные (см. `.env.example` / `README.md`):

```bash
REPORT_INTERVAL_MINUTES=5
ALERT_ON_STATUS_CHANGE=true
# ALLOWED_CHAT_IDS=123456789,987654321
REQUEST_TIMEOUT=15
```

- **Telegram-токен** — @BotFather (`/newbot`).
- **chat ID** — напишите боту `/id`; для группы/канала добавьте бота и отправьте `/id`; `/id`, `/help`, `/start` доступны всем, `/status`,`/nodes`,`/stats` — по `ALLOWED_CHAT_IDS` (по умолчанию `TELEGRAM_CHAT_ID`).
- **Remnawave-токен** — панель → *Settings → API Tokens*, роль `API`, права на чтение нод/системы (`nodes:read`, `system`/`system:read`).
- **REMNAWAVE_URL** — origin панели `https://panel.example.com`; `/api`, `.../api`, reverse-proxy-префиксы поддерживаются.
- Контейнеру нужен исходящий доступ к `https://api.telegram.org` и к панели Remnawave. Если панель в Docker-сети — `REMNAWAVE_URL=http://remnawave:3000` и соедините контейнеры одной сетью; здесь пример без отдельной сети.

## 3. Запуск

```bash
docker compose build
docker compose up -d
# или одной командой:
docker compose up -d --build
```

Логи / статус / остановка / обновление:

```bash
docker compose ps
docker compose logs -f remnawave-tg-bot
docker compose restart remnawave-tg-bot
docker compose down                  # stop+remove container/network; .env остаётся

docker compose up -d --build         # пересборка после обновления исходников
```

`restart: unless-stopped` + `init: true`, `stop_signal: SIGINT`, `stop_grace_period: 20s`.
Контейнер `read_only: true`, `/tmp` как `tmpfs`, `no-new-privileges`, `cap_drop: ALL`, без `ports`, без `volumes`.
Логи `json-file` с ротацией `max-size=10m`, `max-file=3`.

В Telegram проверьте `/status`. `/id` для chat ID. `/stats`. `/nodes`. `/help`.

## 4. Тесты

Юнит-тесты форматирования запускаются **на этапе `docker build`**. Вручную:

```bash
docker compose exec remnawave-tg-bot python -m unittest discover -s tests   # если контейнер запущен
docker build -t remnawave-tg-bot:test .                                     # тесты выполняются при сборке
# локально вне контейнера: python -m unittest discover -s tests
```

## 5. Отладка

```bash
docker compose config                 # проверить compose + .env без запуска
docker compose logs -n 100 remnawave-tg-bot
docker inspect remnawave-tg-bot
```

- `env_file` ошибка/нет `.env` → `cp .env.example .env`, заполнить; `chmod 600`.
- `/status` «нет доступа (401/403)» → `REMNAWAVE_TOKEN`/права токена; «404» → `REMNAWAVE_URL`; «таймаут/сетевая ошибка» → связность/файрвол/Docker-сеть.
- Telegram не получает команды → `ALLOWED_CHAT_IDS`, `/id`, бот добавлен в чат, исходящий доступ к `api.telegram.org`.
- На Ubuntu 26.04 с `systemd` контейнер запускается Docker-сервисом; отдельный systemd-юнит бота **не нужен**. При желании `sudo systemctl enable --now docker`.
- `read_only` + `PYTHONDONTWRITEBYTECODE=1`, поэтому контейнеру не нужно писать в `/app`; временные файлы — `/tmp`.


## 4. Настройки (`.env`)

| Переменная | По умолчанию | Описание |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | — (обязательно) | токен бота от @BotFather |
| `TELEGRAM_CHAT_ID` | — | куда слать периодику и алерты; пусто = периодика выключена |
| `TELEGRAM_MESSAGE_THREAD_ID` | — | ID topic/темы (`message_thread_id`) внутри `TELEGRAM_CHAT_ID`; пусто = основной тред |
| `REPORT_INTERVAL_MINUTES` | `5` | интервал периодической рассылки, минуты; `0` = выключить |
| `ALERT_ON_STATUS_CHANGE` | `true` | уведомлять об изменении статуса ноды |
| `ALLOWED_CHAT_IDS` | `=TELEGRAM_CHAT_ID` | список `chat.id` через запятую, не `message_thread_id`; не задано → `TELEGRAM_CHAT_ID`; `all`/явно пусто → без ограничений |
| `REMNAWAVE_URL` | — (обязательно) | адрес панели, например `https://panel.example.com` |
| `REMNAWAVE_TOKEN` | — (обязательно) | API-токен Remnawave (Bearer) |
| `REQUEST_TIMEOUT` | `15` | таймаут HTTP к панели, секунды |

## Структура

- `bot.py` — Telegram-приложение, команды, периодическая задача, алерты;
- `remnawave.py` — асинхронный клиент Remnawave API;
- `formatting.py` — форматирование в HTML (без зависимостей), человекочитаемые байты/время, разбиение на чанки;
- `config.py` — конфигурация из окружения/`.env`;
- `tests/` — юнит-тесты форматирования.

## Безопасность

- Токены (`TELEGRAM_BOT_TOKEN`, `REMNAWAVE_TOKEN`) храните только в `.env` (он в `.gitignore`); не коммитьте.
- Ограничьте `ALLOWED_CHAT_IDS`. API-токен Remnawave выдавайте минимально необходимыми правами (чтение).
- Бот только **читает** данные панели; никаких изменений нод он не делает.
