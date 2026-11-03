"""Host samples from /proc. The series stays empty when /proc is missing."""

import shutil
import time
from collections import deque
from pathlib import Path

PROC = Path("/proc")
MAX_SAMPLES = 60


def parse_cpu_times(text: str) -> tuple[int, int] | None:
    for line in text.splitlines():
        if not line.startswith("cpu "):
            continue
        numbers = [int(part) for part in line.split()[1:]]
        if len(numbers) < 4:
            return None
        idle = numbers[3] + (numbers[4] if len(numbers) > 4 else 0)
        return idle, sum(numbers)
    return None


def parse_meminfo(text: str) -> tuple[int, int] | None:
    values: dict[str, int] = {}
    for line in text.splitlines():
        key, separator, rest = line.partition(":")
        if not separator or key not in {"MemTotal", "MemAvailable"}:
            continue
        values[key] = int(rest.strip().split()[0]) * 1024
    if "MemTotal" not in values or "MemAvailable" not in values:
        return None
    total = values["MemTotal"]
    return max(0, total - values["MemAvailable"]), total


def parse_netdev(text: str) -> dict[str, tuple[int, int]]:
    found: dict[str, tuple[int, int]] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        name, rest = line.split(":", 1)
        name = name.strip()
        numbers = [int(part) for part in rest.split()]
        if name == "lo" or len(numbers) < 16:
            continue
        found[name] = (numbers[0], numbers[8])
    return found


def parse_default_iface(text: str) -> str | None:
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "00000000":
            return parts[0]
    return None


def _cpu_percent(previous: tuple[int, int] | None, current: tuple[int, int]) -> float:
    if previous is None:
        return 0.0
    idle_delta = current[0] - previous[0]
    total_delta = current[1] - previous[1]
    if total_delta <= 0:
        return 0.0
    busy = 1 - (idle_delta / total_delta)
    return max(0.0, min(100.0, busy * 100))


class HostSeries:
    def __init__(self, root: Path | None = None):
        self.root = root or PROC
        self.samples: deque[dict] = deque(maxlen=MAX_SAMPLES)
        self._cpu: tuple[int, int] | None = None
        self._net: tuple[str, int, int, float] | None = None

    def _text(self, relative: str) -> str | None:
        path = self.root / relative
        if not path.is_file():
            return None
        return path.read_text(encoding="utf-8")

    def sample(self, now: float | None = None) -> dict:
        current = time.time() if now is None else now
        stat = self._text("stat")
        if stat is None:
            return {"available": False}
        cpu = parse_cpu_times(stat)
        mem_text = self._text("meminfo")
        mem = parse_meminfo(mem_text) if mem_text else None
        net_text = self._text("net/dev")
        route_text = self._text("net/route")
        if cpu is None or mem is None or net_text is None:
            return {"available": False}
        devices = parse_netdev(net_text)
        iface = parse_default_iface(route_text or "")
        if iface not in devices:
            iface = next(iter(devices), "")
        rx_bytes, tx_bytes = devices.get(iface, (0, 0))
        rx_bps = 0.0
        tx_bps = 0.0
        if self._net and self._net[0] == iface:
            elapsed = current - self._net[3]
            if elapsed > 0:
                rx_bps = max(0.0, (rx_bytes - self._net[1]) / elapsed)
                tx_bps = max(0.0, (tx_bytes - self._net[2]) / elapsed)
        try:
            disk = shutil.disk_usage("/")
            disk_used, disk_total = disk.used, disk.total
        except OSError:
            disk_used, disk_total = 0, 0
        point = {
            "available": True,
            "at": current,
            "cpu_percent": _cpu_percent(self._cpu, cpu),
            "mem_used": mem[0],
            "mem_total": mem[1],
            "disk_used": disk_used,
            "disk_total": disk_total,
            "rx_bps": rx_bps,
            "tx_bps": tx_bps,
            "iface": iface,
        }
        self._cpu = cpu
        self._net = (iface, rx_bytes, tx_bytes, current)
        self.samples.append(point)
        return point

    def snapshot(self) -> dict:
        if not self.samples:
            if not (self.root / "stat").is_file():
                return {"available": False, "samples": []}
            return {"available": False, "samples": []}
        return {"available": True, "latest": self.samples[-1], "samples": list(self.samples)}


series = HostSeries()
