"""Shared sing-box manager construction and push-to-server helper."""

import logging
from datetime import datetime, timezone

from api.settings import Settings
from services.daughter_sync import sync_all_ready
from services.policy import protocol_included
from services.reconcile import render_desired, sync_resets
from singbox.generator import ConfigRejected, canonical, users_from_accounts
from singbox.manager import SingboxManager
import sb_store

log = logging.getLogger(__name__)
_held_digest: str | None = None


def build_manager(settings: Settings, **kwargs) -> SingboxManager:
    return SingboxManager(
        settings.config_path,
        settings.backup_dir,
        apply_enabled=settings.apply_enabled,
        **kwargs,
    )


def _active_vless_users():
    now = datetime.now(timezone.utc)

    def include(account, protocol):
        return protocol_included(account, protocol, now)

    return users_from_accounts(sb_store.list_accounts(), include)


def push_accounts(settings: Settings, *, log_override: dict | None = None) -> dict:
    global _held_digest
    if not settings.apply_enabled:
        return {
            "changed": False,
            "restarted": False,
            "backup": None,
            "skipped": True,
            "held": False,
            "daughters": [],
        }
    manager = build_manager(settings)
    sync_resets()
    proposed = render_desired(
        manager.read(),
        clash_controller=settings.clash_controller,
        clash_secret=settings.clash_api_secret,
        log_override=log_override,
    )
    digest = canonical(proposed)
    if digest == _held_digest:
        log.warning("Skipping a sing-box apply that failed earlier and has not changed")
        return {
            "changed": False,
            "restarted": False,
            "backup": None,
            "skipped": True,
            "held": True,
            "daughters": [],
        }
    local = {
        "changed": False,
        "restarted": False,
        "backup": None,
        "skipped": False,
        "held": False,
    }
    if digest != canonical(manager.read()):
        try:
            result = manager.apply(proposed)
        except (ConfigRejected, RuntimeError) as exc:
            _held_digest = digest
            log.warning("sing-box reconcile rejected: %s", exc)
            raise
        _held_digest = None
        local = {
            "changed": result.changed,
            "restarted": result.restarted,
            "backup": result.backup,
            "skipped": False,
            "held": False,
        }
    else:
        _held_digest = None

    daughters = []
    try:
        daughters = sync_all_ready(_active_vless_users(), session_secret=settings.session_secret)
    except Exception:  # noqa: BLE001 - local apply already succeeded
        log.exception("Daughter sync fan-out failed")
    return {**local, "daughters": daughters}
