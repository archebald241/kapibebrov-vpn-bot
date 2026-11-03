"""Runtime settings for the Mini App API. Secrets stay in the environment."""

from dataclasses import dataclass
from pathlib import Path

import config


@dataclass(frozen=True)
class Settings:
    bot_token: str
    session_secret: str
    admin_ids: frozenset[int]
    origin: str
    config_path: Path
    backup_dir: Path
    clash_api_url: str
    clash_api_secret: str
    clash_controller: str
    endpoint_host: str
    apply_enabled: bool
    background: bool
    import_legacy: bool


def load_settings() -> Settings:
    if not config.ADMIN_TELEGRAM_ID:
        raise RuntimeError("ADMIN_TELEGRAM_ID is not set in .env")
    origin = config.MINIAPP_ORIGIN
    if not origin and config.MINIAPP_URL:
        origin = config.MINIAPP_URL.rstrip("/")
    return Settings(
        bot_token=config.BOT_TOKEN,
        session_secret=config.SESSION_SECRET,
        admin_ids=frozenset({config.ADMIN_TELEGRAM_ID}),
        origin=origin,
        config_path=config.SINGBOX_CONFIG,
        backup_dir=config.SINGBOX_BACKUP_DIR,
        clash_api_url=config.CLASH_API_URL,
        clash_api_secret=config.CLASH_API_SECRET,
        clash_controller=config.CLASH_API_CONTROLLER,
        endpoint_host=config.VPN_ENDPOINT_HOST,
        apply_enabled=config.SINGBOX_APPLY_ENABLED,
        background=True,
        import_legacy=True,
    )
