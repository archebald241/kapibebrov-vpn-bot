"""Atomic sing-box config apply with backup, check, and rollback.

The manager is the only writer of the sing-box config. Tests inject the check,
restart, and health callbacks so the production service is never restarted.
"""

import fcntl
import json
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from singbox.generator import ConfigRejected, assert_immutable, canonical

_TOKEN = re.compile(r"[A-Za-z0-9+/_=-]{20,}")


def scrub(text: str) -> str:
    return _TOKEN.sub("[redacted]", text or "")


@dataclass
class ApplyResult:
    changed: bool
    restarted: bool
    backup: str | None = None
    rolled_back: bool = False


class SingboxManager:
    def __init__(
        self,
        config_path: Path,
        backup_dir: Path,
        *,
        apply_enabled: bool,
        check_fn=None,
        restart_fn=None,
        health_fn=None,
        health_interval: float = 0.5,
    ):
        self.config_path = Path(config_path)
        self.backup_dir = Path(backup_dir)
        self.apply_enabled = apply_enabled
        self.health_interval = health_interval
        self._check_fn = check_fn or self._default_check
        self._restart_fn = restart_fn or self._default_restart
        self._health_fn = health_fn or self._default_health

    def read(self) -> dict:
        return json.loads(self.config_path.read_text(encoding="utf-8"))

    def apply(self, proposed: dict) -> ApplyResult:
        if not self.apply_enabled:
            raise ConfigRejected("sing-box apply is disabled")
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.backup_dir, 0o700)
        with open(self.backup_dir / ".apply.lock", "a", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_EX)
            try:
                return self._apply_locked(proposed)
            finally:
                fcntl.flock(lock_file, fcntl.LOCK_UN)

    def _apply_locked(self, proposed: dict) -> ApplyResult:
        current_raw = self.config_path.read_bytes()
        current = json.loads(current_raw.decode("utf-8"))
        assert_immutable(current, proposed)
        clash = ((proposed.get("experimental") or {}).get("clash_api") or {})
        controller = str(clash.get("external_controller") or "")
        if proposed.get("experimental") and not controller.startswith("127.0.0.1:"):
            raise ConfigRejected("Clash API must listen on localhost")
        if canonical(current) == canonical(proposed):
            return ApplyResult(changed=False, restarted=False)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup = self.backup_dir / f"config-{stamp}.json"
        backup.write_bytes(current_raw)
        os.chmod(backup, 0o600)
        encoded = (json.dumps(proposed, indent=2, ensure_ascii=False) + "\n").encode()
        tmp = self.config_path.with_suffix(".json.tmp")
        tmp.write_bytes(encoded)
        os.chmod(tmp, 0o600)
        try:
            self._check_fn(tmp)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
        os.replace(tmp, self.config_path)
        os.chmod(self.config_path, 0o600)
        try:
            self._restart_fn()
            if not self._wait_healthy():
                raise RuntimeError("sing-box did not become healthy")
        except Exception as exc:
            self._restore_bytes(current_raw)
            restored = False
            try:
                self._restart_fn()
                restored = self._wait_healthy()
            except Exception:
                restored = False
            message = "sing-box apply failed and the previous config was restored"
            if not restored:
                message += "; health check after rollback failed"
            raise RuntimeError(message) from exc
        return ApplyResult(changed=True, restarted=True, backup=backup.name)

    def restore_backup(self, name: str) -> ApplyResult:
        backup = self._backup_path(name)
        proposed = json.loads(backup.read_text(encoding="utf-8"))
        result = self.apply(proposed)
        result.rolled_back = result.changed
        return result

    def list_backups(self) -> list[dict]:
        if not self.backup_dir.exists():
            return []
        items = []
        for path in sorted(self.backup_dir.glob("config-*.json"), reverse=True):
            stat = path.stat()
            items.append({"name": path.name, "size": stat.st_size, "mtime": int(stat.st_mtime)})
        return items

    def _backup_path(self, name: str) -> Path:
        if Path(name).name != name or not name.startswith("config-") or not name.endswith(".json"):
            raise ConfigRejected("Invalid backup name")
        path = (self.backup_dir / name).resolve()
        root = self.backup_dir.resolve()
        if root != path.parent:
            raise ConfigRejected("Backup path escapes the backup directory")
        if not path.is_file():
            raise ConfigRejected("Backup was not found")
        return path

    def _restore_bytes(self, raw: bytes):
        tmp = self.config_path.with_suffix(".json.restore")
        tmp.write_bytes(raw)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.config_path)

    def _wait_healthy(self) -> bool:
        import time

        for _ in range(20):
            if self._health_fn():
                return True
            time.sleep(self.health_interval)
        return False

    @staticmethod
    def _default_check(path: Path):
        proc = subprocess.run(
            ["sing-box", "check", "-c", str(path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if proc.returncode != 0:
            raise ConfigRejected(scrub(proc.stderr or proc.stdout or "sing-box check failed")[:500])

    @staticmethod
    def _default_restart():
        subprocess.run(
            ["systemctl", "restart", "sing-box"],
            check=True,
            timeout=40,
        )

    def _default_health(self) -> bool:
        active = subprocess.run(
            ["systemctl", "is-active", "--quiet", "sing-box"],
            timeout=10,
            check=False,
        )
        if active.returncode != 0:
            return False
        try:
            cfg = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        expected = ""
        for inbound in cfg.get("inbounds") or []:
            if inbound.get("tag") == "vless-ws":
                expected = str(inbound.get("listen_port") or "")
                break
        if not expected:
            return False
        proc = subprocess.run(
            ["ss", "-lnt"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            return False
        for line in proc.stdout.splitlines():
            parts = line.split()
            if not parts:
                continue
            # iproute2 may print "tcp LISTEN ... addr:port" or "LISTEN ... addr:port".
            if parts[0] not in {"tcp", "tcp6", "LISTEN"} and not parts[0].startswith("tcp"):
                continue
            for token in parts:
                if ":" not in token:
                    continue
                port = token.rsplit(":", 1)[-1]
                if port == expected and ("127.0.0.1" in token or "[::1]" in token):
                    return True
        return False
