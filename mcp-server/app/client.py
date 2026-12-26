"""Asynchronous HTTP client communicating with the FastAPI Commerce API."""

from __future__ import annotations

from typing import Any

import httpx2

from app.config import mcp_settings


class CommerceAPIError(Exception):
    """Structured error raised when the Commerce API rejects or fails a request."""

    def __init__(self, status_code: int, error_code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "error": {
                "code": self.error_code,
                "status_code": self.status_code,
                "message": self.message,
            },
        }


def _classify_error(status_code: int, detail: str) -> str:
    lowered = detail.lower()
    if status_code == 401:
        return "AUTH_INVALID"
    if status_code == 404:
        return "NOT_FOUND"
    if status_code == 409:
        if "another restaurant" in lowered:
            return "MULTIPLE_RESTAURANTS_IN_CART"
        if "already been used" in lowered:
            return "CONFIRMATION_REUSED"
        if "cannot be cancelled" in lowered:
            return "CANCELLATION_NOT_ALLOWED"
        return "CONFLICT"
    if status_code == 400:
        if "closed" in lowered:
            return "RESTAURANT_CLOSED"
        if "allergen" in lowered:
            return "ALLERGEN_CONFLICT"
        if "vegetarian" in lowered or "jain" in lowered or "diet" in lowered:
            return "DIET_CONFLICT"
        if "budget" in lowered:
            return "BUDGET_EXCEEDED"
        if "empty" in lowered:
            return "EMPTY_CART"
        if "expired" in lowered:
            return "CONFIRMATION_EXPIRED"
        return "VALIDATION_ERROR"
    if status_code == 422:
        return "INVALID_INPUT"
    return "COMMERCE_API_ERROR"


class CommerceClient:
    """Async client that forwards requests and bearer tokens to FastAPI."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = (base_url or mcp_settings.commerce_api_base_url).rstrip("/")
        self.timeout = timeout or mcp_settings.request_timeout_seconds
        self._transport = transport

    async def request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        headers: dict[str, str] = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        clean_params = (
            {k: v for k, v in params.items() if v is not None}
            if params
            else None
        )

        try:
            async with httpx2.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                transport=self._transport,
            ) as client:
                response = await client.request(
                    method=method,
                    url=path,
                    headers=headers,
                    params=clean_params,
                    json=json_body,
                )
        except httpx2.HTTPError as exc:
            raise CommerceAPIError(
                status_code=503,
                error_code="COMMERCE_API_UNAVAILABLE",
                message="The Twiggy Commerce API is currently unavailable. Please try again shortly.",
            ) from exc

        if response.status_code >= 400:
            detail = f"Commerce API returned HTTP {response.status_code}"
            try:
                body = response.json()
                if isinstance(body, dict) and isinstance(body.get("detail"), str):
                    detail = body["detail"]
            except Exception:
                pass
            raise CommerceAPIError(
                status_code=response.status_code,
                error_code=_classify_error(response.status_code, detail),
                message=detail,
            )

        return response.json()
