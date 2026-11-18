"""Access decisions, traffic deltas, and observed-session selection.

None of this module claims a handshake-time session limit. Session selection
closes Clash API streams that belong to extra source addresses.
"""

from datetime import datetime, timezone


def parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("T", " ").replace("Z", "")
    if "." in text:
        text = text.split(".", 1)[0]
    parsed = datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
    return parsed.replace(tzinfo=timezone.utc)


def format_ts(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def add_month(value: datetime) -> datetime:
    year = value.year + (1 if value.month == 12 else 0)
    month = 1 if value.month == 12 else value.month + 1
    day = min(value.day, _month_days(year, month))
    return value.replace(year=year, month=month, day=day)


def _month_days(year: int, month: int) -> int:
    if month == 2:
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        return 29 if leap else 28
    return 31 if month in {1, 3, 5, 7, 8, 10, 12} else 30


def block_reason(account: dict, now: datetime) -> str | None:
    status = account.get("status")
    if status == "pending":
        return "pending"
    if status != "active":
        return "disabled"
    expires = parse_ts(account.get("expires_at"))
    if expires is not None and expires <= now:
        return "expired"
    limit = account.get("traffic_limit_bytes")
    if limit is not None and int(account.get("traffic_used_bytes") or 0) >= int(limit):
        return "traffic"
    return None


def subscription_userinfo(account: dict) -> str:
    """Clash subscription-userinfo. Zero total or expire means unlimited."""
    upload = int(account.get("traffic_up_bytes") or 0)
    download = int(account.get("traffic_down_bytes") or 0)
    limit = account.get("traffic_limit_bytes")
    total = 0 if limit is None else int(limit)
    expires = parse_ts(account.get("expires_at"))
    expire = 0 if expires is None else int(expires.timestamp())
    return f"upload={upload}; download={download}; total={total}; expire={expire}"


def traffic_poll_seconds(accounts: list[dict], now: datetime) -> float:
    """Poll faster while an open account is within 5% of its traffic cap."""
    for account in accounts:
        if block_reason(account, now):
            continue
        limit = account.get("traffic_limit_bytes")
        if limit is None:
            continue
        limit_int = int(limit)
        if limit_int <= 0:
            continue
        used = int(account.get("traffic_used_bytes") or 0)
        if used * 100 >= limit_int * 95:
            return 1.0
    return 5.0


def protocol_included(account: dict, protocol: str, now: datetime) -> bool:
    if block_reason(account, now):
        return False
    if protocol == "vless":
        return bool(account.get("vless_enabled")) and bool(account.get("vless_uuid"))
    if protocol == "hy2":
        return bool(account.get("hy2_enabled")) and bool(account.get("hy2_password"))
    return False


def due_resets(accounts: list[dict], now: datetime) -> list[tuple[int, str | None]]:
    """Return account ids whose monthly counter should be cleared, with the next reset."""
    changes = []
    for account in accounts:
        if account.get("traffic_period") != "month":
            continue
        if account.get("traffic_limit_bytes") is None:
            continue
        reset_at = parse_ts(account.get("traffic_reset_at"))
        if reset_at is None:
            changes.append((account["telegram_id"], format_ts(add_month(now))))
            continue
        if reset_at <= now:
            nxt = reset_at
            while nxt <= now:
                nxt = add_month(nxt)
            changes.append((account["telegram_id"], format_ts(nxt)))
    return changes


def traffic_deltas(connections: list[dict], cursors: dict[str, tuple[int, int]]) -> tuple[dict[int, tuple[int, int]], dict[str, tuple[int, int]]]:
    """Positive per-connection deltas only.

    A counter that moves backwards is treated as a reset: nothing is added and
    the cursor snaps to the new absolute value. That under-counts the first
    sample after a reset and never double-counts it.
    """
    additions: dict[int, list[int]] = {}
    updated: dict[str, tuple[int, int]] = {}
    for item in connections:
        conn_id = item["id"]
        telegram_id = item["telegram_id"]
        upload = int(item["upload"])
        download = int(item["download"])
        prev_up, prev_down = cursors.get(conn_id, (0, 0))
        delta_up = upload - prev_up
        delta_down = download - prev_down
        if delta_up < 0 or delta_down < 0:
            delta_up = 0
            delta_down = 0
        bucket = additions.setdefault(telegram_id, [0, 0])
        bucket[0] += delta_up
        bucket[1] += delta_down
        updated[conn_id] = (upload if upload >= prev_up else upload, download if download >= prev_down else download)
        if upload < prev_up or download < prev_down:
            updated[conn_id] = (upload, download)
        else:
            updated[conn_id] = (upload, download)
    return {key: (val[0], val[1]) for key, val in additions.items()}, updated


def excess_connection_ids(connections: list[dict], limits: dict[int, int | None]) -> list[str]:
    """Close streams from the newest source IPs above a per-user limit.

    ``limits`` values of None mean unlimited. Grouping is by source IP, not by
    proxied stream and not by UUID.
    """
    grouped: dict[int, dict[str, list[dict]]] = {}
    for item in connections:
        grouped.setdefault(item["telegram_id"], {}).setdefault(item["source_ip"], []).append(item)
    closing = []
    for telegram_id, by_ip in grouped.items():
        limit = limits.get(telegram_id)
        if limit is None:
            continue
        ordered = sorted(
            by_ip.items(),
            key=lambda pair: min(conn.get("started_at") or "" for conn in pair[1]),
        )
        if limit <= 0:
            extras = ordered
        else:
            extras = ordered[limit:]
        for _ip, conns in extras:
            closing.extend(conn["id"] for conn in conns)
    return closing


def match_connection(metadata: dict, accounts: list[dict], chains: list | None = None) -> tuple[dict | None, str]:
    """Map a Clash connection to an account. The raw user field may be a secret."""
    user = str((metadata or {}).get("user") or "")
    inbound = str((metadata or {}).get("inbound") or "")
    proto_type = str((metadata or {}).get("type") or "").lower()
    if inbound == "hy2" or "hysteria" in proto_type:
        protocol = "hy2"
    else:
        protocol = "vless"
    by_name = {account["clash_name"]: account for account in accounts}
    if user in by_name:
        return by_name[user], protocol
    for chain in chains or []:
        account = by_name.get(str(chain))
        if account is not None:
            return account, protocol
    if protocol == "vless":
        for account in accounts:
            if user and user == account.get("vless_uuid"):
                return account, protocol
    else:
        for account in accounts:
            if user and user == account.get("hy2_password"):
                return account, protocol
    return None, protocol


_LOOPBACK = {"127.0.0.1", "::1", "0.0.0.0", "::"}


def _host_from_addr(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    if text.startswith("["):
        end = text.find("]")
        if end > 1:
            return text[1:end]
    if text.count(":") == 1 and "." in text:
        # IPv4 host:port from some Clash builds.
        return text.split(":", 1)[0]
    return text


def source_ip(metadata: dict) -> str:
    """Client address reported by Clash/sing-box.

    Behind nginx, sing-box uses the leftmost X-Forwarded-For value when present.
    The edge config must pass the real visitor IP there; otherwise every user
    collapses to 127.0.0.1 and active_sessions stays at 1.
    """
    meta = metadata or {}
    raw = meta.get("sourceIP") or meta.get("sourceIp") or meta.get("source") or ""
    return _host_from_addr(str(raw))


def is_loopback_session_source(value: str) -> bool:
    host = _host_from_addr(value)
    return host in _LOOPBACK


def bucket_start(now: datetime) -> str:
    minute = (now.minute // 5) * 5
    floored = now.replace(minute=minute, second=0, microsecond=0)
    return format_ts(floored)
