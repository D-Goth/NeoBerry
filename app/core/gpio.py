import logging
import os
import tempfile
import threading

from core import hardware

log = logging.getLogger("neoberry.gpio")

# [GPI-01]
if "LG_WD" not in os.environ:
    _wd = "/var/lib/neoberry" if os.access("/var/lib/neoberry", os.W_OK) else tempfile.gettempdir()
    os.environ["LG_WD"] = _wd if not os.access(os.getcwd(), os.W_OK) else os.getcwd()
try:
    import RPi.GPIO as _GPIO
    _GPIO.setmode(_GPIO.BCM)
    _GPIO.setwarnings(False)
    _HAS_GPIO = True
    log.info("RPi.GPIO chargé — GPIO réels")
except Exception as exc:
    _HAS_GPIO = False
    log.warning("RPi.GPIO indisponible (%s) — GPIO en simulation", exc)

MODES = ("output", "input")


class GPIOManager:

    def __init__(self):
        self.pins = list(hardware.board()["pins"])
        self._lock = threading.Lock()
        self._mode: dict[int, str] = {p: "free" for p in self.pins}
        self._state: dict[int, bool] = {p: False for p in self.pins}

    # [GPI-02]
    def _reserved(self) -> dict[int, str]:
        reserved = {p: name for p, name in hardware.reserved_pins().items() if p in self.pins}
        if _HAS_GPIO and hasattr(_GPIO, "gpio_function"):
            for pin in self.pins:
                if self._mode[pin] != "free" or pin in reserved:
                    continue
                try:
                    func = _GPIO.gpio_function(pin)
                except Exception:
                    continue
                if func not in (_GPIO.IN, _GPIO.OUT):
                    reserved[pin] = "Fonction alternative"
        return reserved

    def _check(self, pin: int) -> str | None:
        if pin not in self.pins:
            return f"La broche GPIO {pin} n'existe pas sur ce modèle"
        name = self._reserved().get(pin)
        if name:
            return f"GPIO {pin} est utilisée par {name}"
        return None

    # [GPI-03]
    def set_mode(self, pin: int, mode: str) -> dict:
        if mode not in MODES:
            return {"ok": False, "error": "Mode inconnu"}
        error = self._check(pin)
        if error:
            return {"ok": False, "error": error}
        with self._lock:
            if _HAS_GPIO:
                try:
                    if mode == "input":
                        _GPIO.setup(pin, _GPIO.IN, pull_up_down=_GPIO.PUD_DOWN)
                    else:
                        _GPIO.setup(pin, _GPIO.OUT, initial=_GPIO.LOW)
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            self._mode[pin] = mode
            self._state[pin] = False
        return {"ok": True, "pin": pin, "mode": mode}

    def set_pin(self, pin: int, state: bool) -> dict:
        error = self._check(pin)
        if error:
            return {"ok": False, "error": error}
        if self._mode[pin] == "input":
            return {"ok": False, "error": f"GPIO {pin} est en entrée"}
        if self._mode[pin] == "free":
            res = self.set_mode(pin, "output")
            if not res["ok"]:
                return res
        with self._lock:
            if _HAS_GPIO:
                try:
                    _GPIO.output(pin, _GPIO.HIGH if state else _GPIO.LOW)
                except Exception as exc:
                    return {"ok": False, "error": str(exc)}
            self._state[pin] = state
        return {"ok": True, "pin": pin, "state": state}

    # [GPI-04]
    def read_inputs(self) -> dict[int, bool]:
        out = {}
        for pin, mode in self._mode.items():
            if mode != "input":
                continue
            if _HAS_GPIO:
                try:
                    self._state[pin] = bool(_GPIO.input(pin))
                except Exception:
                    continue
            out[pin] = self._state[pin]
        return out

    def snapshot(self) -> dict:
        self.read_inputs()
        reserved = self._reserved()
        b = hardware.board()
        return {
            "simulation": not _HAS_GPIO,
            "header": b["header"],
            "model": b["model"],
            "pins": {
                pin: {"mode": self._mode[pin], "state": self._state[pin],
                      "reserved": reserved.get(pin)}
                for pin in self.pins
            },
        }

    def cleanup(self):
        if _HAS_GPIO:
            try:
                _GPIO.cleanup([p for p, m in self._mode.items() if m != "free"])
            except Exception:
                pass
