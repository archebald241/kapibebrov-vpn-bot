"""Read-only Clash API client. Connection ids are validated before deletion."""

import re

import httpx

_CONN_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


class ClashError(RuntimeError):
    pass


class ClashClient:
    def __init__(self, base_url: str, secret: str, timeout: float = 4.0):
        self.base_url = base_url.rstrip("/")
        self.secret = secret
        self.timeout = timeout

    def connections(self) -> list[dict]:
        if not self.secret:
            raise ClashError("Clash API secret is not configured")
        try:
            response = httpx.get(
                f"{self.base_url}/connections",
                headers={"Authorization": f"Bearer {self.secret}"},
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ClashError("Clash API connections request failed") from exc
        items = payload.get("connections") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise ClashError("Clash API returned an unexpected payload")
        return items

    def close_connection(self, conn_id: str):
        if not _CONN_ID.match(conn_id or ""):
            raise ClashError("Refusing to close a connection with an invalid id")
        try:
            response = httpx.delete(
                f"{self.base_url}/connections/{conn_id}",
                headers={"Authorization": f"Bearer {self.secret}"},
                timeout=self.timeout,
            )
            if response.status_code not in {200, 204, 404}:
                raise ClashError("Clash API failed to close a connection")
        except httpx.HTTPError as exc:
            raise ClashError("Clash API close request failed") from exc
