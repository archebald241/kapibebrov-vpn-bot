"""Import the pre-existing sing-box user without rotating credentials."""

import json
from pathlib import Path

import sb_store
from singbox.generator import inbound_users


def import_legacy_account(config_path: Path, admin_telegram_id: int) -> str:
    """Bind the current sole VLESS user to the admin account.

    Returns ``imported``, ``exists``, or ``skipped``. Credentials already in the
    server config are copied as-is.
    """
    if sb_store.count_accounts():
        return "exists"
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    vless = inbound_users(cfg, "vless-ws")
    if len(vless) != 1:
        return "skipped"
    uuid = vless[0].get("uuid")
    if not uuid:
        return "skipped"
    sb_store.create_account(
        admin_telegram_id,
        display_name="legacy",
        status="active",
        expires_at=None,
        traffic_limit_bytes=None,
        traffic_period="total",
        max_sessions=None,
        vless_enabled=True,
        hy2_enabled=False,
        vless_uuid=uuid,
        legacy_preserved=True,
    )
    return "imported"
