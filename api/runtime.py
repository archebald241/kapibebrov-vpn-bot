"""Shared sing-box manager construction and push-to-server helper."""

import logging
from datetime import datetime, timezone

import sb_store
from api.settings import Settings
from services.daughter_sync import sync_all_ready
from services.policy import protocol_included
from services.reconcile import render_desired, sync_resets
from singbox.generator import ConfigRejected, canonical, users_from_accounts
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


def active_vless_users():
    now = datetime.now(timezone.utc)

    def include(account, protocol):
        return protocol_included(account, protocol, now)

    return users_from_accounts(sb_store.list_accounts(), include)


def push_daughters(settings: Settings, vless_users: list[dict] | None = None) -> list[dict]:
    users = active_vless_users() if vless_users is None else vless_users
    try:
        return sync_all_ready(users, session_secret=settings.session_secret)
    except Exception:  # noqa: BLE001 - caller already finished local work
        log.exception("Daughter sync fan-out failed")
        return []


def push_accounts(settings: Settings, *, log_override: dict | None = None) -> dict:
    """Apply local sing-box users, then always push the same list to ready daughters.

    Daughter sync must not depend on local apply succeeding or being skipped: a
    held local digest previously returned early and left daughters with users=[].
    """
    global _held_digest
    local = {
        "changed": False,
        "restarted": False,
        "backup": None,
        "skipped": False,
        "held": False,
    }

    if not settings.apply_enabled:
        local["skipped"] = True
    else:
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
            local["skipped"] = True
            local["held"] = True
        elif digest == canonical(manager.read()):
            _held_digest = None
        else:
            try:
                result = manager.apply(proposed)
            except (ConfigRejected, RuntimeError) as exc:
                _held_digest = digest
                log.warning("sing-box reconcile rejected: %s", exc)
                # Still try daughters: remote nodes are independent of local apply.
                daughters = push_daughters(settings)
                raise
            _held_digest = None
            local = {
                "changed": result.changed,
                "restarted": result.restarted,
                "backup": result.backup,
                "skipped": False,
                "held": False,
            }

    daughters = push_daughters(settings)
    return {**local, "daughters": daughters}
