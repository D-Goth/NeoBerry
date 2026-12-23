import glob
import os
import platform
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

# [HWD-01]
TYPES = {
    0x00: "A", 0x01: "B", 0x02: "A+", 0x03: "B+", 0x04: "2B", 0x06: "CM1",
    0x08: "3B", 0x09: "Zero", 0x0A: "CM3", 0x0C: "Zero W", 0x0D: "3B+",
    0x0E: "3A+", 0x10: "CM3+", 0x11: "4B", 0x12: "Zero 2 W", 0x13: "400",
    0x14: "CM4", 0x15: "CM4S", 0x17: "5", 0x18: "CM5", 0x19: "500", 0x1A: "CM5 Lite",
}
PROCESSORS = {0: "BCM2835", 1: "BCM2836", 2: "BCM2837", 3: "BCM2711", 4: "BCM2712"}
MEMORY_MB = {0: 256, 1: 512, 2: 1024, 3: 2048, 4: 4096, 5: 8192, 6: 16384}
MAKERS = {0: "Sony UK", 1: "Egoman", 2: "Embest", 3: "Sony Japan", 4: "Embest", 5: "Stadium"}

RADIO = {"3B", "Zero W", "3B+", "3A+", "4B", "Zero 2 W", "400", "5", "500"}
ETHERNET = {"B", "B+", "2B", "3B", "3B+", "4B", "400", "5", "500"}

OLD_CODES = {
    "0002": ("B", 1, 256), "0003": ("B", 1, 256),
    "0004": ("B", 2, 256), "0005": ("B", 2, 256), "0006": ("B", 2, 256),
    "0007": ("A", 2, 256), "0008": ("A", 2, 256), "0009": ("A", 2, 256),
    "000d": ("B", 2, 512), "000e": ("B", 2, 512), "000f": ("B", 2, 512),
    "0010": ("B+", 0, 512), "0011": ("CM1", 0, 512), "0012": ("A+", 0, 256),
    "0013": ("B+", 0, 512), "0014": ("CM1", 0, 512), "0015": ("A+", 0, 256),
}

# [HWD-02]
PINS_40 = list(range(2, 28))
PINS_26_REV1 = [0, 1, 4, 7, 8, 9, 10, 11, 14, 15, 17, 18, 21, 22, 23, 24, 25]
PINS_26_REV2 = [2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 17, 18, 22, 23, 24, 25, 27]


def _read(path: str) -> str | None:
    try:
        return Path(path).read_text(errors="ignore").replace("\x00", "").strip()
    except OSError:
        return None


def _run(*cmd, timeout=3) -> str | None:
    if not shutil.which(cmd[0]):
        return None
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


# [HWD-03]
def decode_revision(code: str) -> dict:
    code = (code or "").strip().lower()
    if not code:
        return {}
    try:
        value = int(code, 16)
    except ValueError:
        return {}
    if value & (1 << 23):
        kind = TYPES.get((value >> 4) & 0xFF, f"type 0x{(value >> 4) & 0xFF:02x}")
        return {
            "type": kind,
            "board_rev": f"1.{value & 0xF}",
            "soc": PROCESSORS.get((value >> 12) & 0xF, "?"),
            "ram_mb": MEMORY_MB.get((value >> 20) & 0x7),
            "maker": MAKERS.get((value >> 16) & 0xF, "?"),
            "header_rev": 0,
        }
    old = OLD_CODES.get(code[-4:])
    if not old:
        return {}
    kind, header_rev, ram = old
    return {"type": kind, "board_rev": code[-4:], "soc": "BCM2835",
            "ram_mb": ram, "maker": "?", "header_rev": header_rev}


@lru_cache(maxsize=1)
def board() -> dict:
    model = _read("/proc/device-tree/model") or ""
    cpuinfo = _read("/proc/cpuinfo") or ""
    match = re.search(r"^Revision\s*:\s*([0-9a-fA-F]+)", cpuinfo, re.M)
    info = decode_revision(match.group(1) if match else "")
    is_pi = model.startswith("Raspberry Pi") or bool(info)
    kind = info.get("type", "")

    if not is_pi:
        pins = PINS_40
    elif kind in ("A", "B"):
        pins = PINS_26_REV1 if info.get("header_rev") == 1 else PINS_26_REV2
    else:
        pins = PINS_40

    return {
        "is_pi": is_pi,
        "model": model or platform.node(),
        "type": kind,
        "soc": info.get("soc", ""),
        "ram_mb": info.get("ram_mb"),
        "board_rev": info.get("board_rev", ""),
        "maker": info.get("maker", ""),
        "revision": match.group(1) if match else "",
        "pins": pins,
        "header": 26 if len(pins) == 17 else 40,
        "expects_radio": kind in RADIO,
        "expects_ethernet": kind in ETHERNET,
        "slow": info.get("soc") == "BCM2835",
        "pi5": kind in ("5", "500", "CM5", "CM5 Lite"),
    }


# [HWD-04]
@lru_cache(maxsize=1)
def firmware() -> dict:
    out = {"firmware": None, "bootloader": None}
    version = _run("vcgencmd", "version")
    if version:
        lines = version.splitlines()
        out["firmware"] = lines[0] if lines else None
    boot = _run("vcgencmd", "bootloader_version")
    if boot:
        out["bootloader"] = boot.splitlines()[0]
    return out


def os_bits() -> dict:
    machine = platform.machine()
    userland = platform.architecture()[0].replace("bit", "")
    return {"kernel_arch": machine, "userland_bits": int(userland) if userland.isdigit() else None}


# [HWD-05]
def input_voltage() -> float | None:
    out = _run("vcgencmd", "pmic_read_adc", "EXT5V_V")
    if not out:
        return None
    match = re.search(r"=([\d.]+)V", out)
    return round(float(match.group(1)), 3) if match else None


def fan_rpm() -> int | None:
    for path in glob.glob("/sys/devices/platform/cooling_fan/hwmon/hwmon*/fan1_input"):
        value = _read(path)
        if value and value.isdigit():
            return int(value)
    return None


# [HWD-06]
def reserved_pins() -> dict:
    reserved = {}
    if glob.glob("/dev/i2c-1"):
        reserved.update({2: "I²C", 3: "I²C"})
    if glob.glob("/dev/spidev0.*"):
        reserved.update({7: "SPI", 8: "SPI", 9: "SPI", 10: "SPI", 11: "SPI"})
    if os.path.exists("/dev/serial0"):
        reserved.update({14: "UART", 15: "UART"})
    if glob.glob("/sys/bus/w1/devices/w1_bus_master*"):
        reserved.setdefault(4, "1-Wire")
    return reserved


def summary() -> dict:
    info = dict(board())
    info.update(firmware())
    info.update(os_bits())
    return info
