"""
NeoBerry v2 — core/network.py
Network monitoring: bandwidth, interface status, internet connectivity.
"""

import time
import logging
import socket

try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    _HAS_PSUTIL = False

log = logging.getLogger("neoberry.network")


class NetworkMonitor:

    def __init__(self):
        self._last_bytes_sent = 0
        self._last_bytes_recv = 0
        self._last_time = time.time()
        self._net_at = 0.0
        self._net_ok = False
        self._ssid_cache = {}
        if _HAS_PSUTIL:
            c = psutil.net_io_counters()
            self._last_bytes_sent = c.bytes_sent
            self._last_bytes_recv = c.bytes_recv

    def bandwidth(self) -> dict:
        """Return upload/download in bytes/s since last call."""
        if not _HAS_PSUTIL:
            return {"upload": 0.0, "download": 0.0}

        now   = time.time()
        delta = max(now - self._last_time, 0.001)
        c = psutil.net_io_counters()

        upload   = (c.bytes_sent - self._last_bytes_sent) / delta
        download = (c.bytes_recv - self._last_bytes_recv) / delta

        self._last_bytes_sent = c.bytes_sent
        self._last_bytes_recv = c.bytes_recv
        self._last_time = now

        return {"upload": round(upload, 1), "download": round(download, 1)}

    def interfaces(self) -> list[dict]:
        """Return active network interfaces with their IP addresses."""
        if not _HAS_PSUTIL:
            return []
        addrs = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
        result = []
        for iface, addr_list in addrs.items():
            if iface == "lo":
                continue
            ipv4 = next((a.address for a in addr_list if a.family == 2), None)
            is_up = stats.get(iface, None)
            result.append({
                "name":  iface,
                "ip":    ipv4 or "",
                "up":    is_up.isup if is_up else False,
                "speed": is_up.speed if is_up else 0,
            })
        return result

    # [NET-01]
    def internet_reachable(self, host: str = "1.1.1.1", port: int = 53) -> bool:
        now = time.time()
        if now - self._net_at < 30:
            return self._net_ok
        try:
            with socket.create_connection((host, port), timeout=1):
                self._net_ok = True
        except OSError:
            self._net_ok = False
        self._net_at = now
        return self._net_ok

    # [NET-02]
    def wifi(self) -> list[dict]:
        out = []
        try:
            lines = open("/proc/net/wireless").read().splitlines()[2:]
        except OSError:
            return out
        for line in lines:
            parts = line.split()
            if len(parts) < 4:
                continue
            iface = parts[0].rstrip(":")
            try:
                level = int(float(parts[3].rstrip(".")))
            except ValueError:
                level = None
            if level is not None and level > 0:
                level -= 256
            out.append({"name": iface, "dbm": level, "ssid": self._ssid(iface)})
        return out

    def _ssid(self, iface: str) -> str | None:
        now = time.time()
        cached = self._ssid_cache.get(iface)
        if cached and now - cached[1] < 60:
            return cached[0]
        ssid = None
        try:
            import subprocess
            r = subprocess.run(["iw", "dev", iface, "link"], capture_output=True, text=True, timeout=2)
            for line in r.stdout.splitlines():
                line = line.strip()
                if line.startswith("SSID:"):
                    ssid = line[5:].strip()
        except Exception:
            pass
        self._ssid_cache[iface] = (ssid, now)
        return ssid

    def snapshot(self) -> dict:
        return {
            "bandwidth":  self.bandwidth(),
            "interfaces": self.interfaces(),
            "internet":   self.internet_reachable(),
            "wifi":       self.wifi(),
        }
