"""Shared sing-box manager construction and push-to-server helper."""

import logging

from api.settings import Settings
from services.reconcile import render_desired, sync_resets
from singbox.generator import ConfigRejected, canonical
from singbox.manager import SingboxManager

log = logging.getLogger(__name__)
_held_digest: str | None = None


def build_manager(settings: Settings, **kwargs) -> SingboxManager:
    return SingboxManager(
        settings.config_path,
        settings.backup_dir,
        apply_enabled=settings.apply_enabled,
        **kwargs,
    )


def push_accounts(settings: Settings, *, log_override: dict | None = None) -> dict:
    global _held_digest
    if not settings.apply_enabled:
        return {"changed": False, "restarted": False, "backup": None, "skipped": True, "held": False}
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
        return {"changed": False, "restarted": False, "backup": None, "skipped": True, "held": True}
    if digest == canonical(manager.read()):
        return {"changed": False, "restarted": False, "backup": None, "skipped": False, "held": False}
    try:
        result = manager.apply(proposed)
    except (ConfigRejected, RuntimeError) as exc:
        _held_digest = digest
        log.warning("sing-box reconcile rejected: %s", exc)
        raise
    _held_digest = None
    return {
        "changed": result.changed,
        "restarted": result.restarted,
        "backup": result.backup,
        "skipped": False,
        "held": False,
    }
