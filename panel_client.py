import logging
from http.cookiejar import CookieJar
from urllib.parse import urljoin

import httpx

from config import PANEL_PASSWORD, PANEL_URL

log = logging.getLogger(__name__)


class PanelClient:
    def __init__(self, base_url: str = PANEL_URL, password: str = PANEL_PASSWORD):
        self.base_url = base_url.rstrip("/") + "/"
        self.password = password
        self._jar = CookieJar()
        self._client = httpx.Client(cookies=self._jar, timeout=30.0)

    def _url(self, path: str) -> str:
        return urljoin(self.base_url, path.lstrip("/"))

    def login(self):
        resp = self._client.post(
            self._url("/api/session"),
            json={"password": self.password},
        )
        resp.raise_for_status()

    def _ensure_auth(self):
        if not self._jar:
            self.login()
            return
        resp = self._client.get(self._url("/api/session"))
        if resp.status_code != 200:
            self.login()
            return
        data = resp.json()
        if not data.get("authenticated"):
            self.login()

    def list_clients(self) -> list[dict]:
        self._ensure_auth()
        resp = self._client.get(self._url("/api/wireguard/client"))
        resp.raise_for_status()
        return resp.json()

    def find_client_by_id(self, client_id: str) -> dict | None:
        for client in self.list_clients():
            if client.get("id") == client_id:
                return client
        return None

    def find_client_by_name(self, name: str) -> dict | None:
        for client in self.list_clients():
            if client.get("name") == name:
                return client
        return None

    def create_client(self, name: str) -> dict:
        self._ensure_auth()
        resp = self._client.post(
            self._url("/api/wireguard/client"),
            json={"name": name},
        )
        resp.raise_for_status()
        client = self.find_client_by_name(name)
        if not client:
            raise RuntimeError("Client created but not found in list")
        return client

    def delete_client(self, client_id: str):
        self._ensure_auth()
        resp = self._client.delete(self._url(f"/api/wireguard/client/{client_id}"))
        resp.raise_for_status()

    def disable_client(self, client_id: str):
        self._ensure_auth()
        resp = self._client.post(
            self._url(f"/api/wireguard/client/{client_id}/disable")
        )
        resp.raise_for_status()

    def enable_client(self, client_id: str):
        self._ensure_auth()
        resp = self._client.post(
            self._url(f"/api/wireguard/client/{client_id}/enable")
        )
        resp.raise_for_status()

    def get_configuration(self, client_id: str) -> str:
        self._ensure_auth()
        resp = self._client.get(
            self._url(f"/api/wireguard/client/{client_id}/configuration")
        )
        resp.raise_for_status()
        return resp.text

    def is_client_online(self, client: dict, max_age_sec: int = 180) -> bool:
        from datetime import datetime, timezone

        hs = client.get("latestHandshakeAt")
        if not hs:
            return False
        try:
            dt = datetime.fromisoformat(hs.replace("Z", "+00:00"))
        except ValueError:
            return False
        age = (datetime.now(timezone.utc) - dt).total_seconds()
        return age <= max_age_sec
