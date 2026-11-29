"""Асинхронный клиент Remnawave API.

Документация API: https://docs.rw/api/
Авторизация: заголовок `Authorization: Bearer <token>`.
Токен создаётся в панели: Settings -> API Tokens (роль/область `API`, нужны права на чтение нод/системы).
"""
from __future__ import annotations

from typing import Any

import httpx

DEFAULT_TIMEOUT = 15.0


class RemnawaveError(RuntimeError):
    """Ошибка обращения к Remnawave API."""


def extract_nodes(data: Any) -> list[dict[str, Any]]:
    """Достаёт список нод из ответа API, учитывая разные формы ответа."""
    response = data
    if isinstance(data, dict):
        response = data.get("response", data)
    if isinstance(response, list):
        return [n for n in response if isinstance(n, dict)]
    if isinstance(response, dict):
        for key in ("nodes", "items", "data", "list"):
            value = response.get(key)
            if isinstance(value, list):
                return [n for n in value if isinstance(n, dict)]
    return []


def unwrap_response(data: Any) -> Any:
    """Возвращает содержимое поля `response`, если оно есть."""
    if isinstance(data, dict) and "response" in data:
        return data["response"]
    return data


class RemnawaveClient:
    def __init__(self, base_url: str, token: str, timeout: float = DEFAULT_TIMEOUT) -> None:
        base = base_url.rstrip("/")
        if not base:
            raise ValueError("base_url пустой")
        # API Remnawave живёт под /api. Поддерживаем и origin, и .../api, и префиксы reverse-proxy.
        self.api_root = base if base.endswith("/api") else f"{base}/api"
        self.token = token
        self.timeout = timeout

    def _url(self, path: str) -> str:
        return self.api_root + path

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
        }

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = self._url(path)
        try:
            async with httpx.AsyncClient(timeout=self.timeout, headers=self._headers) as client:
                resp = await client.get(url, params=params or None)
        except httpx.TimeoutException as exc:
            raise RemnawaveError(f"таймаут запроса к {url}") from exc
        except httpx.HTTPError as exc:
            raise RemnawaveError(f"сетевая ошибка запроса к {url}: {exc}") from exc

        if resp.status_code in (401, 403):
            raise RemnawaveError(
                f"нет доступа ({resp.status_code}). Проверьте REMNAWAVE_TOKEN и его права."
            )
        if resp.status_code == 404:
            raise RemnawaveError(f"эндпоинт не найден (404): {url}. Проверьте REMNAWAVE_URL.")
        if resp.status_code >= 400:
            snippet = resp.text[:200].strip()
            raise RemnawaveError(f"Remnawave вернул {resp.status_code}: {snippet}")

        try:
            return resp.json()
        except ValueError as exc:
            raise RemnawaveError(f"некорректный JSON от {url}: {resp.text[:200]}") from exc

    async def get_nodes(self) -> list[dict[str, Any]]:
        """GET /api/nodes — список нод с их статусом."""
        data = await self._get("/nodes")
        return extract_nodes(data)

    async def get_system_stats(self) -> Any:
        """GET /api/system/stats — системная статистика панели."""
        data = await self._get("/system/stats")
        return unwrap_response(data)

    async def health(self) -> Any:
        """GET /api/system/health — healthcheck панели."""
        data = await self._get("/system/health")
        return unwrap_response(data)
