"""SQLite access for sing-box accounts."""

import secrets
import sqlite3
import uuid
from datetime import datetime, timezone

ALLOWED_ACCOUNT_FIELDS = {
    "display_name",
    "status",
    "expires_at",
    "traffic_limit_bytes",
    "traffic_used_bytes",
    "traffic_up_bytes",
    "traffic_down_bytes",
    "traffic_period",
    "traffic_reset_at",
    "max_sessions",
    "vless_enabled",
    "hy2_enabled",
    "vless_uuid",
    "hy2_password",
    "clash_name",
    "legacy_preserved",
}


def utcnow_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


_ACCOUNT_COLUMNS = (
    "telegram_id",
    "display_name",
    "status",
    "expires_at",
    "traffic_limit_bytes",
    "traffic_used_bytes",
    "traffic_up_bytes",
    "traffic_down_bytes",
    "traffic_period",
    "traffic_reset_at",
    "max_sessions",
    "vless_enabled",
    "hy2_enabled",
    "vless_uuid",
    "hy2_password",
    "clash_name",
    "sub_token",
    "legacy_preserved",
    "created_at",
    "updated_at",
)

ACCOUNT_STATUSES = {"active", "blocked", "pending"}


def _accounts_ddl() -> str:
    return """
        CREATE TABLE sb_accounts (
            telegram_id INTEGER PRIMARY KEY
                REFERENCES users(telegram_id) ON DELETE CASCADE,
            display_name TEXT,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'blocked', 'pending')),
            expires_at TEXT,
            traffic_limit_bytes INTEGER,
            traffic_used_bytes INTEGER NOT NULL DEFAULT 0,
            traffic_up_bytes INTEGER NOT NULL DEFAULT 0,
            traffic_down_bytes INTEGER NOT NULL DEFAULT 0,
            traffic_period TEXT NOT NULL DEFAULT 'month'
                CHECK (traffic_period IN ('month', 'total')),
            traffic_reset_at TEXT,
            max_sessions INTEGER,
            vless_enabled INTEGER NOT NULL DEFAULT 1,
            hy2_enabled INTEGER NOT NULL DEFAULT 1,
            vless_uuid TEXT,
            hy2_password TEXT,
            clash_name TEXT NOT NULL UNIQUE,
            sub_token TEXT,
            legacy_preserved INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """


def _ensure_pending_status(cur):
    """SQLite cannot alter a CHECK. Rebuild the table when pending is missing."""
    row = cur.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'sb_accounts'"
    ).fetchone()
    if row and row[0] and "pending" in row[0]:
        return
    cur.execute("ALTER TABLE sb_accounts RENAME TO sb_accounts_old")
    cur.execute(_accounts_ddl())
    columns = ", ".join(_ACCOUNT_COLUMNS)
    cur.execute(
        f"INSERT INTO sb_accounts ({columns}) SELECT {columns} FROM sb_accounts_old"
    )
    cur.execute("DROP TABLE sb_accounts_old")


def migrate_schema(cur):
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sb_accounts (
            telegram_id INTEGER PRIMARY KEY
                REFERENCES users(telegram_id) ON DELETE CASCADE,
            display_name TEXT,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'blocked', 'pending')),
            expires_at TEXT,
            traffic_limit_bytes INTEGER,
            traffic_used_bytes INTEGER NOT NULL DEFAULT 0,
            traffic_up_bytes INTEGER NOT NULL DEFAULT 0,
            traffic_down_bytes INTEGER NOT NULL DEFAULT 0,
            traffic_period TEXT NOT NULL DEFAULT 'month'
                CHECK (traffic_period IN ('month', 'total')),
            traffic_reset_at TEXT,
            max_sessions INTEGER,
            vless_enabled INTEGER NOT NULL DEFAULT 1,
            hy2_enabled INTEGER NOT NULL DEFAULT 1,
            vless_uuid TEXT,
            hy2_password TEXT,
            clash_name TEXT NOT NULL UNIQUE,
            sub_token TEXT,
            legacy_preserved INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    columns = {row[1] for row in cur.execute("PRAGMA table_info(sb_accounts)")}
    if "sub_token" not in columns:
        cur.execute("ALTER TABLE sb_accounts ADD COLUMN sub_token TEXT")
    missing = cur.execute(
        "SELECT telegram_id FROM sb_accounts WHERE sub_token IS NULL OR sub_token = ''"
    ).fetchall()
    for row in missing:
        cur.execute(
            "UPDATE sb_accounts SET sub_token = ? WHERE telegram_id = ?",
            (secrets.token_urlsafe(32), row[0]),
        )
    _ensure_pending_status(cur)
    cur.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_sb_accounts_sub_token ON sb_accounts(sub_token)"
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sb_traffic_cursor (
            conn_id TEXT PRIMARY KEY,
            telegram_id INTEGER,
            last_up INTEGER NOT NULL,
            last_down INTEGER NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sb_traffic_samples (
            telegram_id INTEGER NOT NULL,
            bucket_start TEXT NOT NULL,
            up_bytes INTEGER NOT NULL DEFAULT 0,
            down_bytes INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (telegram_id, bucket_start)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sb_session_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            protocol TEXT NOT NULL,
            source_ip TEXT NOT NULL,
            started_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            ended_at TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_sb_sessions_open
        ON sb_session_events(telegram_id, ended_at, source_ip)
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sb_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_telegram_id INTEGER,
            action TEXT NOT NULL,
            target_telegram_id INTEGER,
            detail TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sb_control (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sb_servers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            ip TEXT NOT NULL UNIQUE,
            domain TEXT NOT NULL,
            ssh_password_enc TEXT NOT NULL,
            ws_path TEXT NOT NULL UNIQUE,
            bootstrap_status TEXT NOT NULL DEFAULT 'never'
                CHECK (bootstrap_status IN ('never', 'running', 'ok', 'failed')),
            bootstrap_detail TEXT,
            bootstrap_at TEXT,
            reachability TEXT NOT NULL DEFAULT 'unknown'
                CHECK (reachability IN ('unknown', 'connected', 'offline')),
            last_sync_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_sb_servers_ip ON sb_servers(ip)")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_sb_servers_ws_path ON sb_servers(ws_path)")


def _con():
    from database import _connect

    return _connect()


def ensure_user_row(telegram_id: int, display_name: str | None = None):
    con = _con()
    con.execute(
        """
        INSERT OR IGNORE INTO users (telegram_id, telegram_first_name)
        VALUES (?, ?)
        """,
        (telegram_id, display_name),
    )
    con.commit()
    con.close()


def count_accounts() -> int:
    con = _con()
    count = con.execute("SELECT COUNT(*) FROM sb_accounts").fetchone()[0]
    con.close()
    return int(count)


def get_account(telegram_id: int):
    con = _con()
    row = con.execute(
        """
        SELECT a.*, u.telegram_username, u.telegram_first_name
        FROM sb_accounts a
        LEFT JOIN users u ON u.telegram_id = a.telegram_id
        WHERE a.telegram_id = ?
        """,
        (telegram_id,),
    ).fetchone()
    con.close()
    return dict(row) if row else None


def list_accounts():
    con = _con()
    rows = con.execute(
        """
        SELECT a.*, u.telegram_username, u.telegram_first_name
        FROM sb_accounts a
        LEFT JOIN users u ON u.telegram_id = a.telegram_id
        ORDER BY a.created_at, a.telegram_id
        """
    ).fetchall()
    con.close()
    return [dict(row) for row in rows]


def create_account(
    telegram_id: int,
    *,
    display_name: str | None = None,
    status: str = "active",
    expires_at: str | None = None,
    traffic_limit_bytes: int | None = None,
    traffic_period: str = "month",
    traffic_reset_at: str | None = None,
    max_sessions: int | None = None,
    vless_enabled: bool = True,
    hy2_enabled: bool = True,
    vless_uuid: str | None = None,
    hy2_password: str | None = None,
    legacy_preserved: bool = False,
):
    if status not in ACCOUNT_STATUSES:
        raise ValueError("Invalid status")
    if traffic_period not in {"month", "total"}:
        raise ValueError("Invalid traffic period")
    ensure_user_row(telegram_id, display_name)
    now = utcnow_str()
    con = _con()
    con.execute(
        """
        INSERT INTO sb_accounts (
            telegram_id, display_name, status, expires_at, traffic_limit_bytes,
            traffic_period, traffic_reset_at, max_sessions, vless_enabled,
            hy2_enabled, vless_uuid, hy2_password, clash_name, sub_token,
            legacy_preserved, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            telegram_id,
            display_name,
            status,
            expires_at,
            traffic_limit_bytes,
            traffic_period,
            traffic_reset_at,
            max_sessions,
            int(vless_enabled),
            int(hy2_enabled),
            vless_uuid or str(uuid.uuid4()),
            hy2_password or secrets.token_urlsafe(24),
            f"tg-{telegram_id}",
            secrets.token_urlsafe(32),
            int(legacy_preserved),
            now,
            now,
        ),
    )
    con.commit()
    con.close()
    return get_account(telegram_id)


def ensure_account(telegram_id: int, display_name: str | None = None, *, status: str = "pending"):
    """Create a sing-box account on first sight. Return (account, created)."""
    existing = get_account(telegram_id)
    if existing:
        return existing, False
    try:
        return create_account(telegram_id, display_name=display_name, status=status), True
    except sqlite3.IntegrityError:
        found = get_account(telegram_id)
        if not found:
            raise
        return found, False


def get_account_by_sub_token(token: str):
    con = _con()
    row = con.execute(
        """
        SELECT a.*, u.telegram_username, u.telegram_first_name
        FROM sb_accounts a
        LEFT JOIN users u ON u.telegram_id = a.telegram_id
        WHERE a.sub_token = ?
        """,
        (token,),
    ).fetchone()
    con.close()
    return dict(row) if row else None


def update_account(telegram_id: int, **fields):
    unknown = set(fields) - ALLOWED_ACCOUNT_FIELDS
    if unknown:
        raise ValueError(f"Unknown account fields: {sorted(unknown)}")
    if not fields:
        return get_account(telegram_id)
    if "status" in fields and fields["status"] not in ACCOUNT_STATUSES:
        raise ValueError("Invalid status")
    if "traffic_period" in fields and fields["traffic_period"] not in {"month", "total"}:
        raise ValueError("Invalid traffic period")
    assignments = [f"{name} = ?" for name in fields]
    values = list(fields.values())
    assignments.append("updated_at = ?")
    values.append(utcnow_str())
    values.append(telegram_id)
    con = _con()
    cur = con.execute(
        f"UPDATE sb_accounts SET {', '.join(assignments)} WHERE telegram_id = ?",
        values,
    )
    con.commit()
    con.close()
    if cur.rowcount != 1:
        raise KeyError(f"Unknown sing-box account: {telegram_id}")
    return get_account(telegram_id)


def delete_account(telegram_id: int) -> bool:
    con = _con()
    cur = con.execute("DELETE FROM sb_accounts WHERE telegram_id = ?", (telegram_id,))
    con.commit()
    con.close()
    return cur.rowcount == 1


def add_traffic(telegram_id: int, up_bytes: int, down_bytes: int, bucket_start: str):
    if up_bytes < 0 or down_bytes < 0:
        raise ValueError("Traffic deltas must be non-negative")
    if up_bytes == 0 and down_bytes == 0:
        return
    now = utcnow_str()
    con = _con()
    con.execute("BEGIN IMMEDIATE")
    cur = con.execute(
        """
        UPDATE sb_accounts
        SET traffic_used_bytes = traffic_used_bytes + ?,
            traffic_up_bytes = traffic_up_bytes + ?,
            traffic_down_bytes = traffic_down_bytes + ?,
            updated_at = ?
        WHERE telegram_id = ?
        """,
        (up_bytes + down_bytes, up_bytes, down_bytes, now, telegram_id),
    )
    if cur.rowcount != 1:
        con.rollback()
        con.close()
        return
    con.execute(
        """
        INSERT INTO sb_traffic_samples (telegram_id, bucket_start, up_bytes, down_bytes)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(telegram_id, bucket_start) DO UPDATE SET
            up_bytes = up_bytes + excluded.up_bytes,
            down_bytes = down_bytes + excluded.down_bytes
        """,
        (telegram_id, bucket_start, up_bytes, down_bytes),
    )
    con.commit()
    con.close()


def reset_traffic_counters(telegram_id: int, reset_at: str | None):
    con = _con()
    con.execute(
        """
        UPDATE sb_accounts
        SET traffic_used_bytes = 0,
            traffic_up_bytes = 0,
            traffic_down_bytes = 0,
            traffic_reset_at = ?,
            updated_at = ?
        WHERE telegram_id = ?
        """,
        (reset_at, utcnow_str(), telegram_id),
    )
    con.commit()
    con.close()


def load_cursors() -> dict[str, tuple[int, int, int | None]]:
    con = _con()
    rows = con.execute(
        "SELECT conn_id, telegram_id, last_up, last_down FROM sb_traffic_cursor"
    ).fetchall()
    con.close()
    return {
        row["conn_id"]: (row["last_up"], row["last_down"], row["telegram_id"])
        for row in rows
    }


def save_cursors(cursors: dict[str, tuple[int, int, int | None]]):
    """Replace the cursor set in one transaction so a crash cannot double-count."""
    now = utcnow_str()
    con = _con()
    con.execute("BEGIN IMMEDIATE")
    existing = {
        row[0]
        for row in con.execute("SELECT conn_id FROM sb_traffic_cursor").fetchall()
    }
    for conn_id, (up, down, telegram_id) in cursors.items():
        con.execute(
            """
            INSERT INTO sb_traffic_cursor (
                conn_id, telegram_id, last_up, last_down, updated_at
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(conn_id) DO UPDATE SET
                telegram_id = excluded.telegram_id,
                last_up = excluded.last_up,
                last_down = excluded.last_down,
                updated_at = excluded.updated_at
            """,
            (conn_id, telegram_id, up, down, now),
        )
    stale = existing - set(cursors)
    if stale:
        con.executemany(
            "DELETE FROM sb_traffic_cursor WHERE conn_id = ?",
            [(conn_id,) for conn_id in stale],
        )
    con.commit()
    con.close()


def list_samples(telegram_id: int, limit: int = 288):
    con = _con()
    rows = con.execute(
        """
        SELECT bucket_start, up_bytes, down_bytes
        FROM sb_traffic_samples
        WHERE telegram_id = ?
        ORDER BY bucket_start DESC
        LIMIT ?
        """,
        (telegram_id, limit),
    ).fetchall()
    con.close()
    return [dict(row) for row in reversed(rows)]


def list_open_sessions():
    con = _con()
    rows = con.execute(
        """
        SELECT * FROM sb_session_events
        WHERE ended_at IS NULL
        ORDER BY started_at
        """
    ).fetchall()
    con.close()
    return [dict(row) for row in rows]


def apply_session_snapshot(observed: list[dict], seen_at: str):
    """Open, refresh, or close session rows from one successful Clash snapshot."""
    con = _con()
    con.execute("BEGIN IMMEDIATE")
    open_rows = con.execute(
        "SELECT * FROM sb_session_events WHERE ended_at IS NULL"
    ).fetchall()
    index = {
        (row["telegram_id"], row["protocol"], row["source_ip"]): row
        for row in open_rows
    }
    seen = set()
    for item in observed:
        key = (item["telegram_id"], item["protocol"], item["source_ip"])
        seen.add(key)
        current = index.get(key)
        if current:
            con.execute(
                "UPDATE sb_session_events SET last_seen_at = ? WHERE id = ?",
                (seen_at, current["id"]),
            )
        else:
            con.execute(
                """
                INSERT INTO sb_session_events (
                    telegram_id, protocol, source_ip, started_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (key[0], key[1], key[2], seen_at, seen_at),
            )
    for key, row in index.items():
        if key not in seen:
            con.execute(
                "UPDATE sb_session_events SET ended_at = ?, last_seen_at = ? WHERE id = ?",
                (seen_at, seen_at, row["id"]),
            )
    con.commit()
    con.close()


def count_session_events(telegram_id: int) -> int:
    con = _con()
    row = con.execute(
        "SELECT COUNT(*) AS n FROM sb_session_events WHERE telegram_id = ?",
        (telegram_id,),
    ).fetchone()
    con.close()
    return int(row["n"] if row else 0)


def list_session_events(telegram_id: int, limit: int = 100, offset: int = 0):
    con = _con()
    rows = con.execute(
        """
        SELECT id, protocol, source_ip, started_at, last_seen_at, ended_at
        FROM sb_session_events
        WHERE telegram_id = ?
        ORDER BY started_at DESC, id DESC
        LIMIT ? OFFSET ?
        """,
        (telegram_id, limit, offset),
    ).fetchall()
    con.close()
    return [dict(row) for row in rows]


def active_source_ips(telegram_id: int | None = None) -> dict[int, set[str]]:
    con = _con()
    if telegram_id is None:
        rows = con.execute(
            """
            SELECT telegram_id, source_ip FROM sb_session_events
            WHERE ended_at IS NULL
            """
        ).fetchall()
    else:
        rows = con.execute(
            """
            SELECT telegram_id, source_ip FROM sb_session_events
            WHERE ended_at IS NULL AND telegram_id = ?
            """,
            (telegram_id,),
        ).fetchall()
    con.close()
    grouped: dict[int, set[str]] = {}
    for row in rows:
        grouped.setdefault(row["telegram_id"], set()).add(row["source_ip"])
    return grouped


def add_audit(actor_telegram_id: int | None, action: str, target_telegram_id: int | None, detail: str | None):
    con = _con()
    con.execute(
        """
        INSERT INTO sb_audit (actor_telegram_id, action, target_telegram_id, detail)
        VALUES (?, ?, ?, ?)
        """,
        (actor_telegram_id, action, target_telegram_id, detail),
    )
    con.commit()
    con.close()


def list_audit(limit: int = 50):
    con = _con()
    rows = con.execute(
        """
        SELECT id, actor_telegram_id, action, target_telegram_id, detail, created_at
        FROM sb_audit
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    con.close()
    return [dict(row) for row in rows]


def dashboard_counts(now_str: str) -> dict:
    con = _con()
    row = con.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(
                CASE
                    WHEN status = 'active'
                     AND (expires_at IS NULL OR expires_at > ?)
                     AND (
                        traffic_limit_bytes IS NULL
                        OR traffic_used_bytes < traffic_limit_bytes
                     )
                    THEN 1 ELSE 0
                END
            ) AS active,
            SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) AS blocked,
            SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending,
            SUM(
                CASE
                    WHEN expires_at IS NOT NULL AND expires_at <= ? THEN 1 ELSE 0
                END
            ) AS expired,
            COALESCE(SUM(traffic_used_bytes), 0) AS traffic_used_bytes
        FROM sb_accounts
        """,
        (now_str, now_str),
    ).fetchone()
    con.close()
    return {
        "total": row["total"] or 0,
        "active": row["active"] or 0,
        "blocked": row["blocked"] or 0,
        "pending": row["pending"] or 0,
        "expired": row["expired"] or 0,
        "traffic_used_bytes": row["traffic_used_bytes"] or 0,
    }


def prune_history(older_than: str):
    con = _con()
    con.execute(
        "DELETE FROM sb_traffic_samples WHERE bucket_start < ?",
        (older_than,),
    )
    con.execute(
        """
        DELETE FROM sb_session_events
        WHERE ended_at IS NOT NULL AND ended_at < ?
        """,
        (older_than,),
    )
    con.commit()
    con.close()


SERVER_BOOTSTRAP_STATUSES = {"never", "running", "ok", "failed"}
SERVER_REACHABILITY = {"unknown", "connected", "offline"}
_SERVER_PUBLIC_FIELDS = (
    "id",
    "name",
    "ip",
    "domain",
    "ws_path",
    "bootstrap_status",
    "bootstrap_detail",
    "bootstrap_at",
    "reachability",
    "last_sync_at",
    "created_at",
    "updated_at",
)


def _server_public(row) -> dict:
    data = {key: row[key] for key in _SERVER_PUBLIC_FIELDS}
    data["password_set"] = bool(row["ssh_password_enc"])
    return data


def new_ws_path() -> str:
    return f"/edge-{secrets.token_hex(4)}"


def list_servers(*, ready_only: bool = False) -> list[dict]:
    con = _con()
    if ready_only:
        rows = con.execute(
            """
            SELECT * FROM sb_servers
            WHERE bootstrap_status = 'ok'
            ORDER BY id
            """
        ).fetchall()
    else:
        rows = con.execute("SELECT * FROM sb_servers ORDER BY id").fetchall()
    con.close()
    return [_server_public(row) for row in rows]


def list_servers_raw(*, ready_only: bool = False) -> list[dict]:
    """Internal rows including encrypted password material."""
    con = _con()
    if ready_only:
        rows = con.execute(
            """
            SELECT * FROM sb_servers
            WHERE bootstrap_status = 'ok'
            ORDER BY id
            """
        ).fetchall()
    else:
        rows = con.execute("SELECT * FROM sb_servers ORDER BY id").fetchall()
    con.close()
    return [dict(row) for row in rows]


def get_server(server_id: int) -> dict | None:
    con = _con()
    row = con.execute("SELECT * FROM sb_servers WHERE id = ?", (server_id,)).fetchone()
    con.close()
    return _server_public(row) if row else None


def get_server_raw(server_id: int) -> dict | None:
    con = _con()
    row = con.execute("SELECT * FROM sb_servers WHERE id = ?", (server_id,)).fetchone()
    con.close()
    return dict(row) if row else None


def create_server(
    *,
    name: str,
    ip: str,
    domain: str,
    ssh_password_enc: str,
    ws_path: str | None = None,
) -> dict:
    path = ws_path or new_ws_path()
    now = utcnow_str()
    con = _con()
    cur = con.execute(
        """
        INSERT INTO sb_servers (
            name, ip, domain, ssh_password_enc, ws_path,
            bootstrap_status, reachability, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, 'never', 'unknown', ?, ?)
        """,
        (name.strip(), ip.strip(), domain.strip().lower(), ssh_password_enc, path, now, now),
    )
    server_id = int(cur.lastrowid)
    con.commit()
    con.close()
    server = get_server(server_id)
    if server is None:
        raise RuntimeError("Server row was not created")
    return server


def update_server(server_id: int, **fields) -> dict | None:
    allowed = {
        "name",
        "domain",
        "ssh_password_enc",
        "bootstrap_status",
        "bootstrap_detail",
        "bootstrap_at",
        "reachability",
        "last_sync_at",
    }
    updates = {key: value for key, value in fields.items() if key in allowed}
    if "bootstrap_status" in updates and updates["bootstrap_status"] not in SERVER_BOOTSTRAP_STATUSES:
        raise ValueError("Invalid bootstrap status")
    if "reachability" in updates and updates["reachability"] not in SERVER_REACHABILITY:
        raise ValueError("Invalid reachability")
    if not updates:
        return get_server(server_id)
    updates["updated_at"] = utcnow_str()
    assignments = ", ".join(f"{key} = ?" for key in updates)
    con = _con()
    con.execute(
        f"UPDATE sb_servers SET {assignments} WHERE id = ?",
        (*updates.values(), server_id),
    )
    con.commit()
    con.close()
    return get_server(server_id)


def delete_server(server_id: int) -> bool:
    con = _con()
    cur = con.execute("DELETE FROM sb_servers WHERE id = ?", (server_id,))
    con.commit()
    deleted = cur.rowcount > 0
    con.close()
    return deleted


def claim_bootstrap(server_id: int) -> dict | None:
    """Mark bootstrap as running if it is not already running. Returns raw row."""
    now = utcnow_str()
    con = _con()
    con.execute("BEGIN IMMEDIATE")
    row = con.execute("SELECT * FROM sb_servers WHERE id = ?", (server_id,)).fetchone()
    if row is None:
        con.rollback()
        con.close()
        return None
    if row["bootstrap_status"] == "running":
        con.rollback()
        con.close()
        return None
    con.execute(
        """
        UPDATE sb_servers
        SET bootstrap_status = 'running', bootstrap_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (now, now, server_id),
    )
    con.commit()
    refreshed = con.execute("SELECT * FROM sb_servers WHERE id = ?", (server_id,)).fetchone()
    con.close()
    return dict(refreshed) if refreshed else None
