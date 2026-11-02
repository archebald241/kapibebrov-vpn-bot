import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DB_PATH = BASE_DIR / "vpn.db"

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_TELEGRAM_ID = int(os.getenv("ADMIN_TELEGRAM_ID", "885909361"))
MINIAPP_URL = os.getenv("MINIAPP_URL", "").strip()
CLASH_API_URL = os.getenv("CLASH_API_URL", "http://127.0.0.1:9090").strip()
CLASH_API_SECRET = os.getenv("CLASH_API_SECRET", "").strip()
CLASH_API_CONTROLLER = os.getenv("CLASH_API_CONTROLLER", "127.0.0.1:9090").strip()
SESSION_SECRET = os.getenv("SESSION_SECRET", "").strip()
SINGBOX_CONFIG = Path(os.getenv("SINGBOX_CONFIG", "/etc/sing-box/config.json"))
SINGBOX_BACKUP_DIR = Path(os.getenv("SINGBOX_BACKUP_DIR", "/var/backups/sing-box"))
VPN_ENDPOINT_HOST = os.getenv("VPN_ENDPOINT_HOST", "vpn.kapitanov.site").strip()
SINGBOX_APPLY_ENABLED = os.getenv("SINGBOX_APPLY_ENABLED", "").strip() == "1"
MINIAPP_ORIGIN = os.getenv("MINIAPP_ORIGIN", "").strip()
