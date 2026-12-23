import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import pytest

from core import hardware


@pytest.mark.parametrize("code, kind, soc, ram", [
    ("9000c1", "Zero W", "BCM2835", 512),
    ("a02082", "3B", "BCM2837", 1024),
    ("a020d3", "3B+", "BCM2837", 1024),
    ("c03111", "4B", "BCM2711", 4096),
    ("d03114", "4B", "BCM2711", 8192),
    ("902120", "Zero 2 W", "BCM2837", 512),
    ("d04170", "5", "BCM2712", 8192),
    ("a22042", "2B", "BCM2837", 1024),
])
def test_new_style_codes(code, kind, soc, ram):
    info = hardware.decode_revision(code)
    assert (info["type"], info["soc"], info["ram_mb"]) == (kind, soc, ram)


@pytest.mark.parametrize("code, header_rev", [("0002", 1), ("0003", 1), ("000e", 2), ("1000002", 1)])
def test_old_pi1_codes(code, header_rev):
    info = hardware.decode_revision(code)
    assert info["type"] == "B" and info["header_rev"] == header_rev


def test_unknown_code():
    assert hardware.decode_revision("zzz") == {}
    assert hardware.decode_revision("") == {}


def _board(monkeypatch, model, revision):
    files = {"/proc/device-tree/model": model, "/proc/cpuinfo": f"Revision\t: {revision}\n"}
    monkeypatch.setattr(hardware, "_read", lambda p: files.get(p))
    hardware.board.cache_clear()
    try:
        return hardware.board()
    finally:
        hardware.board.cache_clear()


def test_pins_40(monkeypatch):
    b = _board(monkeypatch, "Raspberry Pi 4 Model B Rev 1.1", "c03111")
    assert b["header"] == 40 and b["pins"] == list(range(2, 28))
    assert b["expects_radio"] and not b["slow"]


def test_pins_26_rev1(monkeypatch):
    b = _board(monkeypatch, "Raspberry Pi Model B", "0002")
    assert b["header"] == 26 and 0 in b["pins"] and 27 not in b["pins"]


def test_pins_26_rev2(monkeypatch):
    b = _board(monkeypatch, "Raspberry Pi Model B Rev 2", "000e")
    assert b["header"] == 26 and 27 in b["pins"] and 0 not in b["pins"]


def test_zero_w_is_slow(monkeypatch):
    b = _board(monkeypatch, "Raspberry Pi Zero W Rev 1.1", "9000c1")
    assert b["slow"] and b["expects_radio"] and not b["expects_ethernet"]


def test_pi5_flag(monkeypatch):
    assert _board(monkeypatch, "Raspberry Pi 5 Model B Rev 1.0", "d04170")["pi5"]
