"""Reconcile database accounts into the sing-box user lists."""

import logging
from datetime import datetime, timezone

import sb_store
from services.policy import block_reason, due_resets, protocol_included
from singbox.generator import canonical, render_config, users_from_accounts

log = logging.getLogger(__name__)


def sync_resets(now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    changes = due_resets(sb_store.list_accounts(), now)
    for telegram_id, reset_at in changes:
        account = sb_store.get_account(telegram_id)
        if account and account.get("traffic_reset_at") in {None, ""} and reset_at:
            # First schedule does not wipe usage already collected.
            if account.get("traffic_used_bytes"):
                sb_store.update_account(telegram_id, traffic_reset_at=reset_at)
                continue
        sb_store.reset_traffic_counters(telegram_id, reset_at)
    return len(changes)


def render_desired(base: dict, *, clash_controller: str, clash_secret: str, now: datetime | None = None, log_override: dict | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    accounts = sb_store.list_accounts()
    if not accounts:
        raise RuntimeError("No sing-box accounts are loaded; refusing to rewrite users")

    def include(account, protocol):
        return protocol_included(account, protocol, now)

    vless_users = users_from_accounts(accounts, include)
    allow_empty = True
    return render_config(
        base,
        vless_users,
        clash_controller=clash_controller,
        clash_secret=clash_secret,
        allow_empty_users=allow_empty,
        log_override=log_override,
    )


def reconcile(manager, *, clash_controller: str, clash_secret: str, now: datetime | None = None, log_override: dict | None = None):
    if not manager.apply_enabled:
        log.debug("sing-box apply is disabled; running config was left unchanged")
        return _noop()
    base = manager.read()
    proposed = render_desired(
        base,
        clash_controller=clash_controller,
        clash_secret=clash_secret,
        now=now,
        log_override=log_override,
    )
    if canonical(base) == canonical(proposed):
        return _noop()
    log.info("sing-box user list differs from the database; applying")
    return manager.apply(proposed)


def _noop():
    from singbox.manager import ApplyResult

    return ApplyResult(changed=False, restarted=False)


def account_view(account: dict, now: datetime) -> dict:
    reason = block_reason(account, now)
    limit = account.get("traffic_limit_bytes")
    used = int(account.get("traffic_used_bytes") or 0)
    left = None if limit is None else max(0, int(limit) - used)
    return {
        "telegram_id": account["telegram_id"],
        "display_name": account.get("display_name") or account.get("telegram_first_name"),
        "username": account.get("telegram_username"),
        "status": account.get("status"),
        "block_reason": reason,
        "expires_at": account.get("expires_at"),
        "traffic_limit_bytes": limit,
        "traffic_used_bytes": used,
        "traffic_up_bytes": int(account.get("traffic_up_bytes") or 0),
        "traffic_down_bytes": int(account.get("traffic_down_bytes") or 0),
        "traffic_left_bytes": left,
        "traffic_period": account.get("traffic_period"),
        "traffic_reset_at": account.get("traffic_reset_at"),
        "max_sessions": account.get("max_sessions"),
        "vless_enabled": bool(account.get("vless_enabled")),
        "hy2_enabled": bool(account.get("hy2_enabled")),
        "legacy_preserved": bool(account.get("legacy_preserved")),
        "created_at": account.get("created_at"),
        "clash_name": account.get("clash_name"),
    }
