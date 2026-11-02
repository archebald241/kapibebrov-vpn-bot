import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from config import DB_PATH


def _connect(db_path: str | Path | None = None):
    con = sqlite3.connect(db_path or DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 30000")
    # WAL lets the bot and the Mini App API share one database file.
    try:
        con.execute("PRAGMA journal_mode = WAL")
    except sqlite3.OperationalError:
        pass
    return con


def _create_schema(cur):
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            telegram_username TEXT,
            telegram_first_name TEXT,
            max_configs INTEGER NOT NULL DEFAULT 1 CHECK (max_configs >= 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS configs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
            client_id TEXT NOT NULL UNIQUE,
            client_name TEXT NOT NULL,
            public_key TEXT,
            slot INTEGER NOT NULL,
            limit_disabled INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (telegram_id, slot)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS peer_state (
            client_id TEXT PRIMARY KEY REFERENCES configs(client_id) ON DELETE CASCADE,
            last_endpoint TEXT,
            last_seen_at REAL,
            blocked_until REAL,
            monitor_disabled INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_configs_user ON configs(telegram_id, created_at, id)"
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_configs_public_key ON configs(public_key)"
    )


def init(db_path: str | Path | None = None):
    """Create the current schema and migrate the legacy one-peer users table."""
    con = _connect(db_path)
    cur = con.cursor()
    cur.execute("BEGIN IMMEDIATE")
    table = cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='users'"
    ).fetchone()

    if table:
        columns = {
            row["name"] for row in cur.execute("PRAGMA table_info(users)").fetchall()
        }
        if "client_id" in columns:
            legacy_rows = [
                dict(row) for row in cur.execute("SELECT * FROM users").fetchall()
            ]
            cur.execute("ALTER TABLE users RENAME TO users_legacy")
            _create_schema(cur)
            for row in legacy_rows:
                cur.execute(
                    """
                    INSERT INTO users (
                        telegram_id, telegram_username, telegram_first_name,
                        max_configs, created_at, updated_at
                    ) VALUES (?, ?, ?, 1, COALESCE(?, CURRENT_TIMESTAMP), CURRENT_TIMESTAMP)
                    """,
                    (
                        row["telegram_id"],
                        row.get("telegram_username"),
                        row.get("telegram_first_name"),
                        row.get("created_at"),
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO configs (
                        telegram_id, client_id, client_name, slot, created_at
                    ) VALUES (?, ?, ?, 1, COALESCE(?, CURRENT_TIMESTAMP))
                    """,
                    (
                        row["telegram_id"],
                        row["client_id"],
                        row["client_name"],
                        row.get("created_at"),
                    ),
                )
            cur.execute("DROP TABLE users_legacy")
        else:
            _create_schema(cur)
    else:
        _create_schema(cur)

    from sb_store import migrate_schema

    migrate_schema(cur)
    cur.execute("PRAGMA user_version = 3")
    con.commit()
    con.close()


def upsert_user(
    telegram_id: int,
    *,
    telegram_username: str | None = None,
    telegram_first_name: str | None = None,
):
    con = _connect()
    con.execute(
        """
        INSERT INTO users (telegram_id, telegram_username, telegram_first_name)
        VALUES (?, ?, ?)
        ON CONFLICT(telegram_id) DO UPDATE SET
            telegram_username = excluded.telegram_username,
            telegram_first_name = excluded.telegram_first_name,
            updated_at = CURRENT_TIMESTAMP
        """,
        (telegram_id, telegram_username, telegram_first_name),
    )
    con.commit()
    con.close()


def get_user(telegram_id: int):
    con = _connect()
    row = con.execute(
        """
        SELECT u.*, COUNT(c.id) AS config_count
        FROM users u
        LEFT JOIN configs c ON c.telegram_id = u.telegram_id
        WHERE u.telegram_id = ?
        GROUP BY u.telegram_id
        """,
        (telegram_id,),
    ).fetchone()
    con.close()
    return dict(row) if row else None


def list_users():
    con = _connect()
    rows = con.execute(
        """
        SELECT u.*, COUNT(c.id) AS config_count
        FROM users u
        LEFT JOIN configs c ON c.telegram_id = u.telegram_id
        GROUP BY u.telegram_id
        ORDER BY COALESCE(u.telegram_username, u.telegram_first_name, ''), u.telegram_id
        """
    ).fetchall()
    con.close()
    return [dict(row) for row in rows]


def set_user_limit(telegram_id: int, max_configs: int):
    if max_configs < 0:
        raise ValueError("Config limit cannot be negative")
    con = _connect()
    cur = con.execute(
        """
        UPDATE users
        SET max_configs = ?, updated_at = CURRENT_TIMESTAMP
        WHERE telegram_id = ?
        """,
        (max_configs, telegram_id),
    )
    con.commit()
    con.close()
    if cur.rowcount != 1:
        raise KeyError(f"Unknown Telegram user: {telegram_id}")


def list_configs(telegram_id: int | None = None):
    con = _connect()
    if telegram_id is None:
        rows = con.execute(
            "SELECT * FROM configs ORDER BY telegram_id, created_at, id"
        ).fetchall()
    else:
        rows = con.execute(
            """
            SELECT * FROM configs
            WHERE telegram_id = ?
            ORDER BY created_at, id
            """,
            (telegram_id,),
        ).fetchall()
    con.close()
    return [dict(row) for row in rows]


def get_config(config_id: int, telegram_id: int | None = None):
    con = _connect()
    if telegram_id is None:
        row = con.execute("SELECT * FROM configs WHERE id = ?", (config_id,)).fetchone()
    else:
        row = con.execute(
            "SELECT * FROM configs WHERE id = ? AND telegram_id = ?",
            (config_id, telegram_id),
        ).fetchone()
    con.close()
    return dict(row) if row else None


def get_config_by_client_id(client_id: str):
    con = _connect()
    row = con.execute(
        "SELECT * FROM configs WHERE client_id = ?", (client_id,)
    ).fetchone()
    con.close()
    return dict(row) if row else None


def get_config_by_public_key(public_key: str):
    con = _connect()
    row = con.execute(
        "SELECT * FROM configs WHERE public_key = ?", (public_key,)
    ).fetchone()
    con.close()
    return dict(row) if row else None


def next_slot(telegram_id: int) -> int:
    used = {row["slot"] for row in list_configs(telegram_id)}
    slot = 1
    while slot in used:
        slot += 1
    return slot


def add_config(
    telegram_id: int,
    client_id: str,
    client_name: str,
    slot: int,
    public_key: str | None = None,
):
    con = _connect()
    cur = con.execute(
        """
        INSERT INTO configs (
            telegram_id, client_id, client_name, public_key, slot
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (telegram_id, client_id, client_name, public_key, slot),
    )
    config_id = cur.lastrowid
    con.commit()
    con.close()
    return config_id


def update_config_panel_data(
    client_id: str, *, public_key: str | None = None, client_name: str | None = None
):
    con = _connect()
    con.execute(
        """
        UPDATE configs SET
            public_key = COALESCE(?, public_key),
            client_name = COALESCE(?, client_name),
            updated_at = CURRENT_TIMESTAMP
        WHERE client_id = ?
        """,
        (public_key, client_name, client_id),
    )
    con.commit()
    con.close()


def delete_config(config_id: int, telegram_id: int):
    con = _connect()
    row = con.execute(
        "SELECT * FROM configs WHERE id = ? AND telegram_id = ?",
        (config_id, telegram_id),
    ).fetchone()
    if row:
        con.execute("DELETE FROM configs WHERE id = ?", (config_id,))
        con.commit()
    con.close()
    return dict(row) if row else None


def set_limit_disabled(client_id: str, disabled: bool):
    con = _connect()
    con.execute(
        """
        UPDATE configs
        SET limit_disabled = ?, updated_at = CURRENT_TIMESTAMP
        WHERE client_id = ?
        """,
        (int(disabled), client_id),
    )
    con.commit()
    con.close()


def get_peer_state(client_id: str):
    con = _connect()
    row = con.execute(
        "SELECT * FROM peer_state WHERE client_id = ?", (client_id,)
    ).fetchone()
    con.close()
    return dict(row) if row else None


def save_peer_observation(client_id: str, endpoint: str, seen_at: float):
    con = _connect()
    con.execute(
        """
        INSERT INTO peer_state (client_id, last_endpoint, last_seen_at)
        VALUES (?, ?, ?)
        ON CONFLICT(client_id) DO UPDATE SET
            last_endpoint = excluded.last_endpoint,
            last_seen_at = excluded.last_seen_at
        """,
        (client_id, endpoint, seen_at),
    )
    con.commit()
    con.close()


def set_monitor_block(client_id: str, blocked_until: float):
    con = _connect()
    con.execute(
        """
        INSERT INTO peer_state (client_id, blocked_until, monitor_disabled)
        VALUES (?, ?, 1)
        ON CONFLICT(client_id) DO UPDATE SET
            blocked_until = excluded.blocked_until,
            monitor_disabled = 1
        """,
        (client_id, blocked_until),
    )
    con.commit()
    con.close()


def clear_monitor_block(client_id: str):
    con = _connect()
    con.execute(
        """
        UPDATE peer_state
        SET blocked_until = NULL, monitor_disabled = 0,
            last_endpoint = NULL, last_seen_at = NULL
        WHERE client_id = ?
        """,
        (client_id,),
    )
    con.commit()
    con.close()


def list_monitor_blocks():
    con = _connect()
    rows = con.execute(
        "SELECT * FROM peer_state WHERE monitor_disabled = 1"
    ).fetchall()
    con.close()
    return [dict(row) for row in rows]


def utc_timestamp() -> float:
    return datetime.now(timezone.utc).timestamp()
