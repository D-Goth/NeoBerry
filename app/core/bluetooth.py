import glob
import logging
import re
import socket
import subprocess
import threading
import time
from pathlib import Path

log = logging.getLogger("neoberry.bluetooth")

MAC_RE = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")

BLUEZ = "org.bluez"
IFACE_ADAPTER = "org.bluez.Adapter1"
IFACE_DEVICE = "org.bluez.Device1"
IFACE_AGENT_MGR = "org.bluez.AgentManager1"
IFACE_PROPS = "org.freedesktop.DBus.Properties"
IFACE_OM = "org.freedesktop.DBus.ObjectManager"
AGENT_PATH = "/neoberry/agent"
AGENT_TIMEOUT = 30

# [BTH-01]
try:
    import dbus
    import dbus.mainloop.glib
    import dbus.service
    from gi.repository import GLib

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    _HAS_DBUS = True
except Exception:
    _HAS_DBUS = False


# [BTH-02]
ERRORS = {
    "org.bluez.Error.NotReady": "Adaptateur éteint ou pas encore prêt",
    "org.bluez.Error.Failed": "L'adaptateur a refusé l'opération",
    "org.bluez.Error.InProgress": "Une opération est déjà en cours",
    "org.bluez.Error.AlreadyExists": "Appareil déjà jumelé",
    "org.bluez.Error.AuthenticationFailed": "Échec d'authentification (code refusé ou erroné)",
    "org.bluez.Error.AuthenticationCanceled": "Jumelage annulé",
    "org.bluez.Error.AuthenticationRejected": "Jumelage refusé par l'appareil",
    "org.bluez.Error.AuthenticationTimeout": "Délai de jumelage dépassé",
    "org.bluez.Error.ConnectionAttemptFailed": "Connexion impossible (appareil hors de portée ou éteint ?)",
    "org.bluez.Error.DoesNotExist": "Appareil inconnu de BlueZ",
    "org.bluez.Error.NotAvailable": "Fonction indisponible sur cet adaptateur",
    "org.freedesktop.DBus.Error.AccessDenied": "Accès refusé par D-Bus (droits du service)",
    "org.freedesktop.DBus.Error.NoReply": "BlueZ ne répond pas (délai dépassé)",
    "org.freedesktop.DBus.Error.ServiceUnknown": "Le service bluetooth n'est pas démarré",
    "org.freedesktop.DBus.Error.Spawn.ChildExited": "Le service bluetooth n'est pas démarré",
}


def _err(exc) -> dict:
    name = exc.get_dbus_name() if hasattr(exc, "get_dbus_name") else ""
    msg = ERRORS.get(name)
    if not msg:
        msg = str(exc).split(": ", 1)[-1] or type(exc).__name__
    return {"ok": False, "error": msg, "code": name or type(exc).__name__}


def valid_mac(address: str) -> str | None:
    mac = (address or "").strip().upper()
    return mac if MAC_RE.match(mac) else None


# [BTH-03]
def rfkill_state() -> dict:
    for entry in glob.glob("/sys/class/rfkill/rfkill*"):
        try:
            if Path(entry, "type").read_text().strip() != "bluetooth":
                continue
            soft = Path(entry, "soft").read_text().strip() == "1"
            hard = Path(entry, "hard").read_text().strip() == "1"
            return {"present": True, "soft": soft, "hard": hard}
        except OSError:
            continue
    return {"present": False, "soft": False, "hard": False}


def rfkill_unblock() -> dict:
    tool = "/usr/sbin/rfkill"
    try:
        subprocess.run(["sudo", "-n", tool, "unblock", "bluetooth"],
                       check=True, timeout=5, capture_output=True)
        time.sleep(1)
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": f"Déblocage impossible : {exc}"}


def _dev_dict(path, props) -> dict:
    return {
        "path": str(path),
        "address": str(props.get("Address", "")),
        "name": str(props.get("Alias", props.get("Name", "Inconnu"))),
        "paired": bool(props.get("Paired", False)),
        "connected": bool(props.get("Connected", False)),
        "trusted": bool(props.get("Trusted", False)),
        "rssi": int(props["RSSI"]) if "RSSI" in props else None,
        "icon": str(props.get("Icon", "")),
    }


if _HAS_DBUS:
    # [BTH-04]
    class _Rejected(dbus.DBusException):
        _dbus_error_name = "org.bluez.Error.Rejected"

    class _Canceled(dbus.DBusException):
        _dbus_error_name = "org.bluez.Error.Canceled"

    # [BTH-05]
    class _Agent(dbus.service.Object):
        def __init__(self, bus, manager):
            super().__init__(bus, AGENT_PATH)
            self.m = manager

        def _ask(self, kind, device, reply, error, **extra):
            self.m._agent_request(kind, str(device), reply, error, extra)

        @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
        def Release(self):
            pass

        @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="s",
                             async_callbacks=("reply", "error"))
        def RequestPinCode(self, device, reply, error):
            self._ask("pin", device, reply, error)

        @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="u",
                             async_callbacks=("reply", "error"))
        def RequestPasskey(self, device, reply, error):
            self._ask("passkey", device, reply, error)

        @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="")
        def DisplayPinCode(self, device, pincode):
            self.m._emit("bt_agent_display", {"device": self.m._addr(device), "code": str(pincode)})

        @dbus.service.method("org.bluez.Agent1", in_signature="ouq", out_signature="")
        def DisplayPasskey(self, device, passkey, entered):
            self.m._emit("bt_agent_display", {"device": self.m._addr(device),
                                              "code": f"{int(passkey):06d}", "entered": int(entered)})

        @dbus.service.method("org.bluez.Agent1", in_signature="ou", out_signature="",
                             async_callbacks=("reply", "error"))
        def RequestConfirmation(self, device, passkey, reply, error):
            self._ask("confirm", device, reply, error, code=f"{int(passkey):06d}")

        @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="",
                             async_callbacks=("reply", "error"))
        def RequestAuthorization(self, device, reply, error):
            self._ask("authorize", device, reply, error)

        @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="")
        def AuthorizeService(self, device, uuid):
            dev = self.m._dev_props(device)
            if not dev.get("Trusted", False):
                raise _Rejected("Service refusé : appareil non approuvé")

        @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
        def Cancel(self):
            self.m._agent_cancel()


class BluetoothManager:

    def __init__(self):
        self.on_event = None
        self._lock = threading.Lock()
        self._scanning = False
        self._scan_timer = None
        self._pending = None
        self._bus = None
        self._adapter_path = None
        self._agent = None
        self._agent_ok = False
        self._sim = not _HAS_DBUS
        if self._sim:
            log.warning("dbus/gi absents — Bluetooth en simulation")
            self._init_sim()
        else:
            self._start_loop()

    # [BTH-06]
    def _emit(self, name, payload):
        if self.on_event:
            try:
                self.on_event(name, payload)
            except Exception as exc:
                log.debug("emit %s: %s", name, exc)

    def _start_loop(self):
        loop = GLib.MainLoop()
        threading.Thread(target=loop.run, name="bluez-loop", daemon=True).start()
        try:
            self._bus = dbus.SystemBus()
            self._bus.add_signal_receiver(self._on_added, "InterfacesAdded", IFACE_OM, BLUEZ)
            self._bus.add_signal_receiver(self._on_removed, "InterfacesRemoved", IFACE_OM, BLUEZ)
            self._bus.add_signal_receiver(self._on_owner, "NameOwnerChanged",
                                          "org.freedesktop.DBus", arg0=BLUEZ)
            self._bus.add_signal_receiver(self._on_props, "PropertiesChanged", IFACE_PROPS, BLUEZ,
                                          path_keyword="path")
            self._register_agent()
        except Exception as exc:
            log.error("Connexion BlueZ impossible : %s", exc)

    # [BTH-07]
    def _register_agent(self):
        try:
            if self._agent is None:
                self._agent = _Agent(self._bus, self)
            mgr = dbus.Interface(self._bus.get_object(BLUEZ, "/org/bluez"), IFACE_AGENT_MGR)
            mgr.RegisterAgent(AGENT_PATH, "KeyboardDisplay")
            mgr.RequestDefaultAgent(AGENT_PATH)
            self._agent_ok = True
            log.info("Agent de jumelage NeoBerry enregistré")
        except dbus.DBusException as exc:
            if exc.get_dbus_name() == "org.bluez.Error.AlreadyExists":
                self._agent_ok = True
            else:
                log.warning("Agent de jumelage non enregistré : %s", exc)
        except Exception as exc:
            log.warning("Agent de jumelage non enregistré : %s", exc)

    # [BTH-08]
    def _objects(self) -> dict:
        om = dbus.Interface(self._bus.get_object(BLUEZ, "/"), IFACE_OM)
        return om.GetManagedObjects()

    def _adapter(self):
        if self._adapter_path is None:
            for path, ifaces in self._objects().items():
                if IFACE_ADAPTER in ifaces:
                    self._adapter_path = str(path)
                    break
        if self._adapter_path is None:
            raise RuntimeError("Aucun adaptateur Bluetooth trouvé")
        return self._adapter_path

    def _props(self, path):
        return dbus.Interface(self._bus.get_object(BLUEZ, path), IFACE_PROPS)

    def _dev_props(self, path) -> dict:
        try:
            return dict(self._props(path).GetAll(IFACE_DEVICE))
        except Exception:
            return {}

    def _addr(self, path) -> str:
        return str(self._dev_props(path).get("Address", path))

    def _device_path(self, mac):
        for path, ifaces in self._objects().items():
            dev = ifaces.get(IFACE_DEVICE)
            if dev and str(dev.get("Address", "")).upper() == mac:
                return path
        raise RuntimeError("Appareil inconnu de BlueZ — relancez un scan")

    def _call_async(self, path, method, event, mac, timeout=60):
        def ok(*_):
            self._emit(event, {"address": mac, "ok": True})
            self._emit_device(path)

        def ko(exc):
            res = _err(exc)
            res["address"] = mac
            self._emit(event, res)

        iface = dbus.Interface(self._bus.get_object(BLUEZ, path), IFACE_DEVICE)
        getattr(iface, method)(reply_handler=ok, error_handler=ko, timeout=timeout)

    def _emit_device(self, path):
        props = self._dev_props(path)
        if props:
            self._emit("bt_device_update", _dev_dict(path, props))

    # [BTH-09]
    def _on_owner(self, name, old, new):
        self._adapter_path = None
        self._agent_ok = False
        if new:
            GLib.timeout_add_seconds(1, lambda: (self._register_agent(), False)[1])
        self._emit("bt_status", self.status())

    def _on_added(self, path, ifaces):
        if IFACE_DEVICE in ifaces:
            self._emit("bt_device_found", _dev_dict(path, ifaces[IFACE_DEVICE]))
        elif IFACE_ADAPTER in ifaces:
            self._adapter_path = None
            self._emit("bt_status", self.status())

    def _on_removed(self, path, ifaces):
        if IFACE_DEVICE in ifaces:
            self._emit("bt_device_removed", {"path": str(path)})
        elif IFACE_ADAPTER in ifaces:
            self._adapter_path = None
            self._emit("bt_status", self.status())

    def _on_props(self, iface, changed, invalidated, path=None):
        if iface == IFACE_DEVICE:
            self._emit_device(path)
        elif iface == IFACE_ADAPTER and {"Powered", "Discovering"} & set(changed):
            if "Discovering" in changed:
                self._scanning = bool(changed["Discovering"])
            self._emit("bt_status", self.status())

    # [BTH-10]
    def _agent_request(self, kind, device_path, reply, error, extra):
        with self._lock:
            if self._pending:
                self._pending["error"](_Canceled("Remplacée par une nouvelle demande"))
            req_id = f"{int(time.time() * 1000)}"
            self._pending = {"id": req_id, "kind": kind, "reply": reply, "error": error}
        GLib.timeout_add_seconds(AGENT_TIMEOUT, self._agent_expire, req_id)
        payload = {"id": req_id, "kind": kind, "device": self._addr(device_path),
                   "name": str(self._dev_props(device_path).get("Alias", ""))}
        payload.update(extra)
        self._emit("bt_agent_request", payload)

    def _agent_expire(self, req_id):
        with self._lock:
            if self._pending and self._pending["id"] == req_id:
                self._pending["error"](_Rejected("Délai de réponse dépassé"))
                self._pending = None
                self._emit("bt_agent_done", {"id": req_id, "expired": True})
        return False

    def _agent_cancel(self):
        with self._lock:
            req = self._pending
            self._pending = None
        if req:
            self._emit("bt_agent_done", {"id": req["id"], "canceled": True})

    def agent_reply(self, req_id: str, accept: bool, value: str = "") -> dict:
        if self._sim:
            return {"ok": True}
        with self._lock:
            req = self._pending
            if not req or req["id"] != req_id:
                return {"ok": False, "error": "Demande expirée ou inconnue"}
            self._pending = None
        kind = req["kind"]

        def send():
            if not accept:
                req["error"](_Rejected("Refusé par l'utilisateur"))
            elif kind == "pin":
                req["reply"](dbus.String(value))
            elif kind == "passkey":
                req["reply"](dbus.UInt32(int(value)))
            else:
                req["reply"]()
            return False

        if kind == "pin" and accept and not (1 <= len(value) <= 16):
            return {"ok": False, "error": "Code PIN : 1 à 16 caractères"}
        if kind == "passkey" and accept and not (value.isdigit() and int(value) <= 999999):
            return {"ok": False, "error": "Clé : 6 chiffres maximum"}
        GLib.idle_add(send)
        self._emit("bt_agent_done", {"id": req_id})
        return {"ok": True}

    # [BTH-11]
    def status(self) -> dict:
        rf = rfkill_state()
        st = {"simulation": self._sim, "rfkill": rf, "adapter": None,
              "powered": False, "scanning": self._scanning, "issue": None}
        if self._sim:
            st.update(powered=self._sim_power, adapter="hci0 (simulation)")
            return st
        if rf["hard"]:
            st["issue"] = {"code": "rfkill_hard", "message": "Bluetooth bloqué matériellement (interrupteur ou firmware)"}
            return st
        if rf["soft"]:
            st["issue"] = {"code": "rfkill_soft", "message": "Bluetooth bloqué par rfkill", "action": "unblock"}
            return st
        if self._bus is None:
            st["issue"] = {"code": "dbus", "message": "D-Bus système inaccessible"}
            return st
        if not self._agent_ok:
            self._register_agent()
        try:
            path = self._adapter()
            props = self._props(path).GetAll(IFACE_ADAPTER)
            st["adapter"] = f"{path.rsplit('/', 1)[-1]} — {props.get('Address', '')}"
            st["powered"] = bool(props.get("Powered", False))
            st["scanning"] = self._scanning = bool(props.get("Discovering", False))
            if not st["powered"]:
                st["issue"] = {"code": "powered_off", "message": "Adaptateur éteint", "action": "power"}
        except dbus.DBusException as exc:
            st["issue"] = {"code": "bluez", "message": _err(exc)["error"]}
        except Exception as exc:
            st["issue"] = {"code": "no_adapter", "message": str(exc)}
        return st

    def unblock(self) -> dict:
        if self._sim:
            return {"ok": True}
        res = rfkill_unblock()
        self._emit("bt_status", self.status())
        return res

    def set_power(self, on: bool) -> dict:
        if self._sim:
            self._sim_power = on
            return {"ok": True, "powered": on}
        rf = rfkill_state()
        if on and rf["soft"]:
            rfkill_unblock()
        try:
            self._props(self._adapter()).Set(IFACE_ADAPTER, "Powered", dbus.Boolean(on))
            return {"ok": True, "powered": on}
        except dbus.DBusException as exc:
            res = _err(exc)
            if on and res["code"] == "org.bluez.Error.Failed":
                res["error"] = ("La puce refuse de s'allumer : vérifiez l'alimentation "
                                "(sous-tension), puis `dmesg | grep -i bluetooth`")
            return res
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # [BTH-12]
    def start_scan(self, duration: int = 30) -> dict:
        if self._sim:
            if self._scanning:
                return {"ok": False, "error": ERRORS["org.bluez.Error.InProgress"]}
            self._scanning = True
            threading.Thread(target=self._sim_scan, args=(duration,), daemon=True).start()
            return {"ok": True, "scanning": True}
        try:
            path = self._adapter()
            adapter = dbus.Interface(self._bus.get_object(BLUEZ, path), IFACE_ADAPTER)
            try:
                adapter.SetDiscoveryFilter({"Transport": dbus.String("auto"),
                                            "DuplicateData": dbus.Boolean(False)})
            except dbus.DBusException:
                pass
            adapter.StartDiscovery()
            self._scanning = True
            for p, ifaces in self._objects().items():
                if IFACE_DEVICE in ifaces and not ifaces[IFACE_DEVICE].get("Paired", False):
                    self._emit("bt_device_found", _dev_dict(p, ifaces[IFACE_DEVICE]))
            if self._scan_timer:
                GLib.source_remove(self._scan_timer)
            self._scan_timer = GLib.timeout_add_seconds(duration, self._auto_stop)
            return {"ok": True, "scanning": True}
        except dbus.DBusException as exc:
            return _err(exc)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _auto_stop(self):
        self._scan_timer = None
        self.stop_scan()
        return False

    def stop_scan(self) -> dict:
        was = self._scanning
        self._scanning = False
        if self._sim:
            return {"ok": True, "scanning": False}
        try:
            if was:
                adapter = dbus.Interface(self._bus.get_object(BLUEZ, self._adapter()), IFACE_ADAPTER)
                adapter.StopDiscovery()
            return {"ok": True, "scanning": False}
        except dbus.DBusException as exc:
            if exc.get_dbus_name() == "org.bluez.Error.Failed":
                return {"ok": True, "scanning": False}
            return _err(exc)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # [BTH-13]
    def pair(self, mac: str) -> dict:
        if self._sim:
            return self._sim_set(mac, "bt_pair_result", paired=True, trusted=True)
        try:
            path = self._device_path(mac)
            if self._scanning:
                self.stop_scan()

            def done_trust(*_):
                try:
                    self._props(path).Set(IFACE_DEVICE, "Trusted", dbus.Boolean(True))
                except Exception:
                    pass
                self._emit("bt_pair_result", {"address": mac, "ok": True})
                self._emit_device(path)

            def failed(exc):
                res = _err(exc)
                res["address"] = mac
                self._emit("bt_pair_result", res)

            dev = dbus.Interface(self._bus.get_object(BLUEZ, path), IFACE_DEVICE)
            dev.Pair(reply_handler=done_trust, error_handler=failed, timeout=90)
            return {"ok": True, "pending": True}
        except dbus.DBusException as exc:
            return _err(exc)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def connect(self, mac: str) -> dict:
        if self._sim:
            return self._sim_set(mac, "bt_connect_result", connected=True)
        try:
            self._call_async(self._device_path(mac), "Connect", "bt_connect_result", mac)
            return {"ok": True, "pending": True}
        except dbus.DBusException as exc:
            return _err(exc)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def disconnect(self, mac: str) -> dict:
        if self._sim:
            return self._sim_set(mac, "bt_connect_result", connected=False)
        try:
            self._call_async(self._device_path(mac), "Disconnect", "bt_connect_result", mac, timeout=15)
            return {"ok": True, "pending": True}
        except dbus.DBusException as exc:
            return _err(exc)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def set_trusted(self, mac: str, trusted: bool) -> dict:
        if self._sim:
            return self._sim_set(mac, None, trusted=trusted)
        try:
            path = self._device_path(mac)
            self._props(path).Set(IFACE_DEVICE, "Trusted", dbus.Boolean(trusted))
            return {"ok": True}
        except dbus.DBusException as exc:
            return _err(exc)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def remove(self, mac: str) -> dict:
        if self._sim:
            self._sim_devices = [d for d in self._sim_devices if d["address"] != mac]
            return {"ok": True}
        try:
            path = self._device_path(mac)
            adapter = dbus.Interface(self._bus.get_object(BLUEZ, self._adapter()), IFACE_ADAPTER)
            adapter.RemoveDevice(path)
            return {"ok": True}
        except dbus.DBusException as exc:
            return _err(exc)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # [BTH-14]
    def send_data(self, mac: str, data: str, channel: int = 1) -> dict:
        payload = data.encode("utf-8")
        if not payload or len(payload) > 4096:
            return {"ok": False, "error": "Message vide ou trop long (4 Ko max)"}
        if not 1 <= channel <= 30:
            return {"ok": False, "error": "Canal RFCOMM invalide (1 à 30)"}
        if self._sim:
            return {"ok": True, "bytes_sent": len(payload)}
        if not hasattr(socket, "AF_BLUETOOTH"):
            return {"ok": False, "error": "RFCOMM non supporté par ce Python"}
        try:
            with socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM) as s:
                s.settimeout(8)
                s.connect((mac, channel))
                s.sendall(payload)
            return {"ok": True, "bytes_sent": len(payload)}
        except OSError as exc:
            return {"ok": False, "error": f"RFCOMM canal {channel} : {exc.strerror or exc}"}

    # [BTH-15]
    def list_devices(self) -> list[dict]:
        if self._sim:
            return list(self._sim_devices)
        try:
            return [_dev_dict(p, i[IFACE_DEVICE]) for p, i in self._objects().items() if IFACE_DEVICE in i]
        except Exception as exc:
            log.debug("list_devices: %s", exc)
            return []

    def list_paired(self) -> list[dict]:
        return [d for d in self.list_devices() if d["paired"]]

    def snapshot(self) -> dict:
        st = self.status()
        st["paired"] = self.list_paired()
        st["power"] = st["powered"]
        return st

    # [BTH-16]
    def _init_sim(self):
        self._sim_power = True
        self._sim_devices = [
            {"path": "/sim/dev_01", "address": "AA:BB:CC:DD:EE:01", "name": "Casque audio",
             "paired": True, "connected": False, "trusted": True, "rssi": -55, "icon": "audio-headphones"},
            {"path": "/sim/dev_02", "address": "AA:BB:CC:DD:EE:02", "name": "Souris",
             "paired": True, "connected": True, "trusted": True, "rssi": -42, "icon": "input-mouse"},
        ]

    def _sim_scan(self, duration):
        found = [
            {"path": "/sim/dev_11", "address": "FF:EE:DD:CC:BB:01", "name": "Enceinte",
             "paired": False, "connected": False, "trusted": False, "rssi": -72, "icon": "audio-speakers"},
            {"path": "/sim/dev_12", "address": "FF:EE:DD:CC:BB:02", "name": "Téléphone",
             "paired": False, "connected": False, "trusted": False, "rssi": -85, "icon": "phone"},
            {"path": "/sim/dev_13", "address": "FF:EE:DD:CC:BB:03", "name": "Clavier",
             "paired": False, "connected": False, "trusted": False, "rssi": -61, "icon": "input-keyboard"},
        ]
        end = time.time() + duration
        for dev in found:
            if not self._scanning or time.time() > end:
                break
            time.sleep(1.5)
            if not any(d["address"] == dev["address"] for d in self._sim_devices):
                self._sim_devices.append(dict(dev))
            self._emit("bt_device_found", dev)
        self._scanning = False
        self._emit("bt_status", self.status())

    def _sim_set(self, mac, event, **fields):
        for dev in self._sim_devices:
            if dev["address"] == mac:
                dev.update(fields)
                if event:
                    self._emit(event, {"address": mac, "ok": True})
                self._emit("bt_device_update", dict(dev))
                return {"ok": True, "pending": bool(event)}
        return {"ok": False, "error": "Appareil inconnu"}
