"""
NeoBerry v2 — app.py
Flask + Flask-SocketIO  |  async_mode=threading (pas besoin d'eventlet)
"""

import os, threading, time, logging
from flask import Flask, render_template, redirect, url_for, request, jsonify
from flask_login import LoginManager, login_required, current_user
from flask_socketio import SocketIO, emit, join_room

from core.auth    import User, pam_authenticate, dev_hint
from core.gpio    import GPIOManager
from core.system  import SystemMonitor
from core.network import NetworkMonitor
from core.storage import StorageMonitor
from core.battery import BatteryMonitor
from core.bluetooth import BluetoothManager, valid_mac
from core.security import LoginThrottle, check_csrf, csrf_token, security_headers
from core.settings import Settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s  %(message)s")
log = logging.getLogger("neoberry")

app = Flask(__name__)
app.secret_key = os.environ.get("NEOBERRY_SECRET", os.urandom(32))
# [SYS-04]
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.environ.get("NEOBERRY_CERT")),
    PERMANENT_SESSION_LIFETIME=12 * 3600,
)
app.before_request(check_csrf)
app.after_request(security_headers)
app.jinja_env.globals["csrf_token"] = csrf_token
throttle = LoginThrottle()
settings = Settings()

# ── IMPORTANT: threading, pas eventlet ──────────────────────────────────────
socketio = SocketIO(app, async_mode="threading", manage_session=False,
                    logger=False, engineio_logger=False)

login_manager = LoginManager(app)
login_manager.login_view = "login"

gpio    = GPIOManager()
system  = SystemMonitor()
network = NetworkMonitor()
storage = StorageMonitor()
battery = BatteryMonitor()
bt      = BluetoothManager()
# [SYS-02]
AUTH_ROOM = "authenticated"
bt.on_event = lambda name, payload: socketio.emit(name, payload, to=AUTH_ROOM)

# ── Auth ─────────────────────────────────────────────────────────────────────

@login_manager.user_loader
def load_user(uid): return User(uid)

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()[:64]
        ip = request.remote_addr or "?"
        wait = throttle.blocked(ip, username)
        if wait:
            log.warning("Connexion bloquée (trop d'essais) : %s depuis %s", username, ip)
            return render_template("login.html", dev_hint=dev_hint(),
                                   error=f"Trop de tentatives. Réessayez dans {wait // 60 + 1} min."), 429
        user, err = pam_authenticate(username, request.form.get("password", ""))
        if user:
            from flask import session
            from flask_login import login_user
            throttle.success(ip, username)
            session.clear()
            login_user(user)
            session.permanent = True
            return redirect(url_for("dashboard"))
        throttle.failure(ip, username)
        return render_template("login.html", error=err, dev_hint=dev_hint()), 401
    return render_template("login.html", dev_hint=dev_hint())

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    from flask import session
    from flask_login import logout_user
    logout_user()
    session.clear()
    return redirect(url_for("login"))

@app.route("/api/settings", methods=["GET", "POST"])
@login_required
def api_settings():
    if request.method == "GET":
        return jsonify(settings.all())
    res = settings.update(request.get_json(force=True) or {})
    return jsonify(res), (200 if res["ok"] else 400)

@app.route("/")
@login_required
def dashboard():
    return render_template("index.html", username=current_user.id)

# ── GPIO ─────────────────────────────────────────────────────────────────────

@app.route("/api/gpio/<int:pin>", methods=["POST"])
@login_required
def gpio_toggle(pin):
    state  = bool(request.get_json(force=True).get("state", False))
    result = gpio.set_pin(pin, state)
    socketio.emit("gpio_state", {"pin": pin, "state": state}, to=AUTH_ROOM)
    return jsonify(result)

@app.route("/api/gpio/<int:pin>/mode", methods=["POST"])
@login_required
def gpio_mode(pin):
    mode   = request.get_json(force=True).get("mode","output")
    return jsonify(gpio.set_mode(pin, mode))

# ── Bluetooth ────────────────────────────────────────────────────────────────

def _mac_or_400(address):
    mac = valid_mac(address)
    if not mac:
        return None, (jsonify({"ok": False, "error": "Adresse MAC invalide"}), 400)
    return mac, None

@app.route("/api/bluetooth/status", methods=["GET"])
@login_required
def bt_status():            return jsonify(bt.status())

@app.route("/api/bluetooth/unblock", methods=["POST"])
@login_required
def bt_unblock():           return jsonify(bt.unblock())

@app.route("/api/bluetooth/power", methods=["POST"])
@login_required
def bt_power():
    return jsonify(bt.set_power(bool(request.get_json(force=True).get("on", True))))

@app.route("/api/bluetooth/scan/start", methods=["POST"])
@login_required
def bt_scan_start():        return jsonify(bt.start_scan())

@app.route("/api/bluetooth/scan/stop", methods=["POST"])
@login_required
def bt_scan_stop():         return jsonify(bt.stop_scan())

@app.route("/api/bluetooth/<action>/<address>", methods=["POST"])
@login_required
def bt_device_action(action, address):
    mac, bad = _mac_or_400(address)
    if bad:
        return bad
    actions = {
        "pair":       bt.pair,
        "connect":    bt.connect,
        "disconnect": bt.disconnect,
        "remove":     bt.remove,
        "trust":      lambda m: bt.set_trusted(m, True),
        "untrust":    lambda m: bt.set_trusted(m, False),
    }
    if action not in actions:
        return jsonify({"ok": False, "error": "Action inconnue"}), 404
    log.info("Bluetooth %s %s par %s", action, mac, current_user.id)
    return jsonify(actions[action](mac))

@app.route("/api/bluetooth/agent", methods=["POST"])
@login_required
def bt_agent_reply():
    d = request.get_json(force=True) or {}
    return jsonify(bt.agent_reply(str(d.get("id", "")), bool(d.get("accept")), str(d.get("value", ""))))

@app.route("/api/bluetooth/send", methods=["POST"])
@login_required
def bt_send():
    d = request.get_json(force=True) or {}
    mac, bad = _mac_or_400(d.get("address", ""))
    if bad:
        return bad
    try:
        channel = int(d.get("channel", 1))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Canal invalide"}), 400
    return jsonify(bt.send_data(mac, str(d.get("message", "")), channel))

@app.route("/api/bluetooth/devices", methods=["GET"])
@login_required
def bt_devices():           return jsonify({"devices": bt.list_devices()})

# ── Système ──────────────────────────────────────────────────────────────────

# [SYS-01]
SERVICE_NAME = os.environ.get("NEOBERRY_SERVICE", "neoberry")

def _sudo(*cmd, timeout=15):
    import subprocess
    try:
        r = subprocess.run(["sudo", "-n", *cmd], capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            log.error("sudo %s : %s", " ".join(cmd), r.stderr.strip())
        return r.returncode == 0, r.stderr.strip()
    except Exception as exc:
        log.error("sudo %s : %s", " ".join(cmd), exc)
        return False, str(exc)

@app.route("/api/system/reboot",   methods=["POST"])
@login_required
def sys_reboot():
    log.warning("Reboot par %s", current_user.id)
    threading.Timer(1.0, lambda: _sudo("/usr/sbin/reboot")).start()
    return jsonify({"ok": True, "message": "Redémarrage…"})

@app.route("/api/system/shutdown", methods=["POST"])
@login_required
def sys_shutdown():
    log.warning("Shutdown par %s", current_user.id)
    threading.Timer(1.0, lambda: _sudo("/usr/sbin/shutdown", "-h", "now")).start()
    return jsonify({"ok": True, "message": "Extinction…"})

@app.route("/api/system/update", methods=["POST"])
@login_required
def sys_update():
    log.info("Update demandé par %s", current_user.id)
    def _run():
        ok, _ = _sudo("/usr/bin/apt-get", "update", timeout=600)
        if ok:
            _sudo("/usr/bin/apt-get", "upgrade", "-y", timeout=3600)
    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"ok": True, "message": "Mise à jour lancée en arrière-plan…"})

@app.route("/api/system/restart", methods=["POST"])
@login_required
def sys_restart():
    log.info("Restart NeoBerry par %s", current_user.id)
    threading.Timer(1.0, lambda: _sudo("/usr/bin/systemctl", "restart", SERVICE_NAME)).start()
    return jsonify({"ok": True, "message": "NeoBerry redémarre…"})

@app.route("/api/system/info", methods=["GET"])
@login_required
def sys_info():
    try:
        return jsonify(system.full_info())
    except Exception as e:
        log.error("sys_info error: %s", e)
        snap = {}
        try:    snap = system.snapshot()
        except: pass
        try:    snap["os"] = system.os_info()
        except: snap["os"] = {"os":"—","hostname":"—","architecture":"—","last_update":"—"}
        return jsonify(snap)

@app.route("/api/system/autostart", methods=["GET"])
@login_required
def sys_autostart_status():
    import subprocess
    try:
        result = subprocess.run(
            ["systemctl", "is-enabled", SERVICE_NAME],
            capture_output=True, text=True, timeout=3
        )
        enabled = result.stdout.strip() == "enabled"
        return jsonify({"ok": True, "enabled": enabled})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e), "enabled": False})

@app.route("/api/system/autostart", methods=["POST"])
@login_required
def sys_autostart_set():
    enable = bool(request.get_json(force=True).get("enable", True))
    action = "enable" if enable else "disable"
    ok, err = _sudo("/usr/bin/systemctl", action, SERVICE_NAME)
    if ok:
        return jsonify({"ok": True, "enabled": enable})
    return jsonify({"ok": False, "error": err or "Commande refusée"})

@app.route("/api/battery",   methods=["GET"])
@login_required
def api_battery():          return jsonify(battery.snapshot())

# ── WebSocket ────────────────────────────────────────────────────────────────

@socketio.on("connect")
def ws_connect():
    if not current_user.is_authenticated:
        return False
    join_room(AUTH_ROOM)
    with _clients_lock:
        _clients["n"] += 1
    log.info("WS connect: %s", request.sid)
    emit("system_snapshot", {
        "gpio":    gpio.snapshot(),
        "system":  system.snapshot(),
        "network": network.snapshot(),
        "storage": storage.snapshot(),
        "battery": battery.snapshot(),
        "bt":      bt.snapshot(),
    })

@socketio.on("disconnect")
def ws_disconnect():
    if current_user.is_authenticated:
        with _clients_lock:
            _clients["n"] = max(0, _clients["n"] - 1)
    log.info("WS disconnect: %s", request.sid)

@socketio.on("gpio_toggle")
def ws_gpio_toggle(data):
    if not current_user.is_authenticated:
        return {"ok": False, "error": "Authentification requise"}
    pin, state = int(data.get("pin",0)), bool(data.get("state",False))
    result = gpio.set_pin(pin, state)
    emit("gpio_state", {"pin": pin, "state": state}, to=AUTH_ROOM)
    return result

# ── Push loop ────────────────────────────────────────────────────────────────

# [SYS-05]
_clients = {"n": 0}
_clients_lock = threading.Lock()

def _push_loop():
    while True:
        time.sleep(settings.get("interval"))
        if _clients["n"] <= 0:
            continue
        try:
            socketio.emit("metrics", {
                "gpio":    gpio.read_inputs(),
                "system":  system.snapshot(),
                "network": network.snapshot(),
                "storage": storage.snapshot(),
                "battery": battery.snapshot(),
            }, to=AUTH_ROOM)
        except Exception as e:
            log.error("Push loop: %s", e)

threading.Thread(target=_push_loop, daemon=True).start()

if __name__ == "__main__":
    log.info("NeoBerry v2 — démarrage")
    socketio.run(app, host="0.0.0.0", port=5000, debug=False, use_reloader=False)
