import json
import logging
import os
import threading
from pathlib import Path

from core import hardware

log = logging.getLogger("neoberry.settings")

# [CFG-01]
_SYSTEM_DIR = Path("/var/lib/neoberry")
DATA_DIR = Path(os.environ.get("NEOBERRY_DATA") or
                (_SYSTEM_DIR if os.access(_SYSTEM_DIR, os.W_OK) else Path(__file__).resolve().parent.parent / "data"))
FILE = DATA_DIR / "settings.json"
LIMITS = {"interval": (1, 30)}


class Settings:

    def __init__(self):
        self._lock = threading.Lock()
        default_interval = 5 if hardware.board()["slow"] else 2
        self._data = {"interval": default_interval}
        try:
            stored = json.loads(FILE.read_text())
            self._data.update({k: v for k, v in stored.items() if k in LIMITS})
        except (OSError, ValueError):
            pass

    def get(self, key):
        return self._data[key]

    def all(self) -> dict:
        return dict(self._data)

    # [CFG-02]
    def update(self, values: dict) -> dict:
        clean = {}
        for key, (low, high) in LIMITS.items():
            if key not in values:
                continue
            try:
                value = int(values[key])
            except (TypeError, ValueError):
                return {"ok": False, "error": f"Valeur invalide : {key}"}
            if not low <= value <= high:
                return {"ok": False, "error": f"{key} doit être entre {low} et {high}"}
            clean[key] = value
        with self._lock:
            self._data.update(clean)
            try:
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                tmp = FILE.with_suffix(".tmp")
                tmp.write_text(json.dumps(self._data))
                tmp.replace(FILE)
            except OSError as exc:
                log.warning("Réglages non enregistrés : %s", exc)
        return {"ok": True, "settings": self.all()}
