import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from core.security import LoginThrottle
from core.settings import Settings


def test_throttle_blocks_after_five_failures():
    t = LoginThrottle()
    for _ in range(4):
        t.failure("10.0.0.1", "pi")
    assert t.blocked("10.0.0.1", "pi") == 0
    t.failure("10.0.0.1", "pi")
    assert t.blocked("10.0.0.1", "pi") > 0
    assert t.blocked("10.0.0.2", "pi") == 0


def test_throttle_reset_on_success():
    t = LoginThrottle()
    for _ in range(4):
        t.failure("10.0.0.1", "pi")
    t.success("10.0.0.1", "pi")
    t.failure("10.0.0.1", "pi")
    assert t.blocked("10.0.0.1", "pi") == 0


def test_settings_validation(tmp_path, monkeypatch):
    import core.settings as cs
    monkeypatch.setattr(cs, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cs, "FILE", tmp_path / "settings.json")
    s = Settings()
    assert not s.update({"interval": 0})["ok"]
    assert not s.update({"interval": "abc"})["ok"]
    assert s.update({"interval": 10})["ok"]
    assert Settings().get("interval") == 10
