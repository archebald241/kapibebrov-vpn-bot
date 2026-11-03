import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
# override=True: the file wins over a value already injected into the process.
load_dotenv(BASE_DIR / ".env", override=True)

DB_PATH = BASE_DIR / "vpn.db"

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
def _admin_telegram_id() -> int:
    raw = os.getenv("ADMIN_TELEGRAM_ID", "").strip()
    if not raw:
        return 0
    return int(raw)


ADMIN_TELEGRAM_ID = _admin_telegram_id()
MINIAPP_URL = os.getenv("MINIAPP_URL", "").strip()
CLASH_API_URL = os.getenv("CLASH_API_URL", "http://127.0.0.1:9090").strip()
CLASH_API_SECRET = os.getenv("CLASH_API_SECRET", "").strip()
CLASH_API_CONTROLLER = os.getenv("CLASH_API_CONTROLLER", "127.0.0.1:9090").strip()
SESSION_SECRET = os.getenv("SESSION_SECRET", "").strip()
SINGBOX_CONFIG = Path(os.getenv("SINGBOX_CONFIG", "/etc/sing-box/config.json"))
SINGBOX_BACKUP_DIR = Path(os.getenv("SINGBOX_BACKUP_DIR", "/var/backups/sing-box"))


def _hostname(value: str) -> str:
    text = value.strip()
    if not text:
        return ""
    parsed = urlparse(text if "://" in text else f"//{text}")
    return (parsed.hostname or "").strip()


def _endpoint_host() -> str:
    explicit = os.getenv("VPN_ENDPOINT_HOST", "").strip()
    if explicit:
        return explicit
    for key in ("MINIAPP_URL", "MINIAPP_ORIGIN"):
        host = _hostname(os.getenv(key, ""))
        if host:
            return host
    return ""


VPN_ENDPOINT_HOST = _endpoint_host()
SINGBOX_APPLY_ENABLED = os.getenv("SINGBOX_APPLY_ENABLED", "").strip() == "1"
MINIAPP_ORIGIN = os.getenv("MINIAPP_ORIGIN", "").strip()
