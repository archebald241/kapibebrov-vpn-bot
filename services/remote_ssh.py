"""Thin Paramiko helpers for daughter-node bootstrap and user sync."""

from __future__ import annotations

import socket
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

import paramiko


class RemoteSSHError(RuntimeError):
    """Raised when an SSH command or transfer fails."""


@dataclass(frozen=True)
class CommandResult:
    command: str
    exit_code: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.exit_code == 0


@contextmanager
def ssh_session(
    *,
    host: str,
    password: str,
    username: str = "root",
    port: int = 22,
    timeout: float = 20,
) -> Iterator[paramiko.SSHClient]:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(
            hostname=host,
            port=port,
            username=username,
            password=password,
            timeout=timeout,
            banner_timeout=timeout,
            auth_timeout=timeout,
            allow_agent=False,
            look_for_keys=False,
        )
    except (paramiko.SSHException, socket.error, OSError, TimeoutError) as exc:
        client.close()
        raise RemoteSSHError(f"SSH connect to {host} failed: {exc}") from exc
    try:
        yield client
    finally:
        client.close()


def run(
    client: paramiko.SSHClient,
    command: str,
    *,
    timeout: float = 120,
    check: bool = True,
) -> CommandResult:
    try:
        _stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
        exit_code = stdout.channel.recv_exit_status()
        out = stdout.read().decode("utf-8", errors="replace")
        err = stderr.read().decode("utf-8", errors="replace")
    except (paramiko.SSHException, socket.error, OSError, TimeoutError) as exc:
        raise RemoteSSHError(f"SSH command failed: {exc}") from exc
    result = CommandResult(command=command, exit_code=exit_code, stdout=out, stderr=err)
    if check and not result.ok:
        detail = (err or out or f"exit {exit_code}").strip()
        raise RemoteSSHError(f"Command failed ({exit_code}): {command}\n{detail}")
    return result


def write_file(client: paramiko.SSHClient, remote_path: str, content: str, *, mode: int = 0o644):
    data = content.encode("utf-8")
    try:
        sftp = client.open_sftp()
        try:
            with sftp.file(remote_path, "w") as handle:
                handle.write(data)
            sftp.chmod(remote_path, mode)
        finally:
            sftp.close()
    except (paramiko.SSHException, OSError) as exc:
        raise RemoteSSHError(f"Failed to write {remote_path}: {exc}") from exc


def write_bytes(client: paramiko.SSHClient, remote_path: str, data: bytes, *, mode: int = 0o644):
    try:
        sftp = client.open_sftp()
        try:
            with sftp.file(remote_path, "wb") as handle:
                handle.write(data)
            sftp.chmod(remote_path, mode)
        finally:
            sftp.close()
    except (paramiko.SSHException, OSError) as exc:
        raise RemoteSSHError(f"Failed to write {remote_path}: {exc}") from exc


def probe(host: str, password: str, *, username: str = "root", port: int = 22) -> None:
    with ssh_session(host=host, password=password, username=username, port=port, timeout=12) as client:
        run(client, "true", timeout=10)
