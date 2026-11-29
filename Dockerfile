# syntax=docker/dockerfile:1

# Контейнер не зависит от ОС хоста; хост Ubuntu Server 26.04 запускает Docker Engine.
# Стабильный slim Python (требуется Python 3.10+; проект проверен на 3.12/3.15).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=UTF-8 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=UTC

WORKDIR /app

# Непривилегированный пользователь.
RUN groupadd -r app \
    && useradd -r -g app -d /app -s /usr/sbin/nologin app

# Зависимости отдельным слоем.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Код и тесты. Никакого .env в образ не копируем (.dockerignore).
COPY --chown=app:app bot.py remnawave.py formatting.py config.py ./
COPY --chown=app:app tests ./tests

# Синтаксис + импорт + юнит-тесты форматирования.
RUN python -m py_compile bot.py remnawave.py formatting.py config.py \
    && python -c "import bot; print('import ok')" \
    && python -m unittest discover -s tests

USER app

CMD ["python", "bot.py"]
