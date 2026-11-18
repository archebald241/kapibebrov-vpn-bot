"""Poll Clash API for traffic deltas and source-IP session control."""

import logging
from datetime import datetime, timezone

import sb_store
from services.policy import (
    bucket_start,
    excess_connection_ids,
    is_loopback_session_source,
    match_connection,
    source_ip,
    traffic_deltas,
)
from singbox.clash import ClashError

log = logging.getLogger(__name__)


def _normalized(raw_connections: list[dict], accounts: list[dict], now: datetime) -> list[dict]:
    rows = []
    for item in raw_connections:
        metadata = item.get("metadata") or {}
        account, protocol = match_connection(metadata, accounts, item.get("chains") or [])
        if account is None:
            continue
        ip = source_ip(metadata)
        conn_id = str(item.get("id") or "")
        if not conn_id or not ip:
            continue
        started = str(item.get("start") or "")
        rows.append(
            {
                "id": conn_id,
                "telegram_id": account["telegram_id"],
                "protocol": protocol,
                "source_ip": ip,
                "upload": int(item.get("upload") or 0),
                "download": int(item.get("download") or 0),
                "started_at": started or now.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
    return rows


def collect_traffic(clash, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    accounts = sb_store.list_accounts()
    raw = clash.connections()
    rows = _normalized(raw, accounts, now)
    cursors = {
        conn_id: (up, down)
        for conn_id, (up, down, _tid) in sb_store.load_cursors().items()
    }
    additions, updated = traffic_deltas(
        [
            {
                "id": row["id"],
                "telegram_id": row["telegram_id"],
                "upload": row["upload"],
                "download": row["download"],
            }
            for row in rows
        ],
        cursors,
    )
    bucket = bucket_start(now)
    total = 0
    for telegram_id, (up, down) in additions.items():
        sb_store.add_traffic(telegram_id, up, down, bucket)
        total += up + down
    sb_store.save_cursors(
        {
            conn_id: (up, down, next((row["telegram_id"] for row in rows if row["id"] == conn_id), None))
            for conn_id, (up, down) in updated.items()
        }
    )
    return total


def observe_sessions(clash, now: datetime | None = None) -> list[str]:
    """Record observed source IPs and return connection ids that exceed the limit."""
    now = now or datetime.now(timezone.utc)
    accounts = sb_store.list_accounts()
    raw = clash.connections()
    rows = _normalized(raw, accounts, now)
    if rows:
        loopback = sum(1 for row in rows if is_loopback_session_source(row["source_ip"]))
        if loopback == len(rows):
            log.warning(
                "All %s Clash sources look like loopback; nginx is not passing "
                "the real client IP via X-Forwarded-For (see deploy/vpn-miniapp.nginx)",
                len(rows),
            )
    sb_store.apply_session_snapshot(
        [
            {
                "telegram_id": row["telegram_id"],
                "protocol": row["protocol"],
                "source_ip": row["source_ip"],
            }
            for row in rows
        ],
        now.strftime("%Y-%m-%d %H:%M:%S"),
    )
    limits = {account["telegram_id"]: account.get("max_sessions") for account in accounts}
    return excess_connection_ids(rows, limits)


def enforce_sessions(clash) -> int:
    try:
        closing = observe_sessions(clash)
    except ClashError:
        log.warning("Clash API is unavailable; session snapshot was not updated")
        return 0
    closed = 0
    for conn_id in closing:
        try:
            clash.close_connection(conn_id)
            closed += 1
        except ClashError:
            log.warning("Failed to close an excess observed session")
    if closed:
        log.info("Closed %s streams over the observed source-IP limit", closed)
    return closed
