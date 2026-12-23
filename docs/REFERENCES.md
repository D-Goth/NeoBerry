# Références du code

Chaque bloc de code est repéré par un code `[MOD-NN]`. Ce fichier donne sa définition et un extrait du code d'origine.

| Préfixe | Module |
|---|---|
| BTH | `app/core/bluetooth.py` — Bluetooth côté serveur |
| BTJ | `app/static/js/bluetooth.js` — Bluetooth côté interface |
| AUT | `app/core/auth.py` — authentification PAM |
| SEC | `app/core/security.py` — CSRF, en-têtes, anti-brute-force |
| CFG | `app/core/settings.py` — réglages persistants |
| HWD | `app/core/hardware.py` — détection du modèle |
| GPI | `app/core/gpio.py` — GPIO côté serveur |
| GPJ | `app/static/js/widgets/gpio.js` — GPIO côté interface |
| NET | `app/core/network.py` — réseau |
| NTJ | `app/static/js/widgets/network.js` — widget Réseau |
| SYS | `app/app.py`, `app/core/system.py` — routes système, WebSocket, métriques |
| APP | `app/static/js/app.js` — client principal |
| DOC | `packaging/files/neoberry-doctor` — diagnostic |
| PKG | `packaging/` — paquet Debian |

## BTH-01

**Fichier :** `app/core/bluetooth.py`

Import optionnel de dbus-python et PyGObject, et branchement de la boucle GLib comme boucle D-Bus par défaut. Sans ces paquets, le module passe en simulation.

```python
try:
    import dbus
    import dbus.mainloop.glib
    import dbus.service
    from gi.repository import GLib

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    _HAS_DBUS = True
    …
```

## BTH-02

**Fichier :** `app/core/bluetooth.py`

Table de traduction des erreurs D-Bus/BlueZ en messages français affichés dans l'interface. `_err()` l'utilise pour toutes les réponses d'erreur.

```python
ERRORS = {
    "org.bluez.Error.NotReady": "Adaptateur éteint ou pas encore prêt",
    "org.bluez.Error.Failed": "L'adaptateur a refusé l'opération",
    "org.bluez.Error.InProgress": "Une opération est déjà en cours",
    "org.bluez.Error.AlreadyExists": "Appareil déjà jumelé",
    "org.bluez.Error.AuthenticationFailed": "Échec d'authentification (code refusé ou erroné)",
    "org.bluez.Error.AuthenticationCanceled": "Jumelage annulé",
    "org.bluez.Error.AuthenticationRejected": "Jumelage refusé par l'appareil",
    …
```

## BTH-03

**Fichier :** `app/core/bluetooth.py`

Lecture de l'état rfkill dans /sys/class/rfkill (blocage logiciel ou matériel) et déblocage via `sudo -n rfkill unblock bluetooth` (autorisé par le fichier sudoers).

```python
def rfkill_state() -> dict:
    for entry in glob.glob("/sys/class/rfkill/rfkill*"):
        try:
            if Path(entry, "type").read_text().strip() != "bluetooth":
                continue
            soft = Path(entry, "soft").read_text().strip() == "1"
            hard = Path(entry, "hard").read_text().strip() == "1"
            return {"present": True, "soft": soft, "hard": hard}
    …
```

## BTH-04

**Fichier :** `app/core/bluetooth.py`

Exceptions D-Bus renvoyées à BlueZ par l'agent pour refuser ou annuler une demande de jumelage.

```python
    class _Rejected(dbus.DBusException):
        _dbus_error_name = "org.bluez.Error.Rejected"

    class _Canceled(dbus.DBusException):
        _dbus_error_name = "org.bluez.Error.Canceled"
```

## BTH-05

**Fichier :** `app/core/bluetooth.py`

Agent de jumelage BlueZ (interface org.bluez.Agent1, capacité KeyboardDisplay). Les demandes qui exigent une réponse (PIN, clé, confirmation, autorisation) sont différées et transmises à l'interface.

```python
    class _Agent(dbus.service.Object):
        def __init__(self, bus, manager):
            super().__init__(bus, AGENT_PATH)
            self.m = manager

        def _ask(self, kind, device, reply, error, **extra):
            self.m._agent_request(kind, str(device), reply, error, extra)
```

## BTH-06

**Fichier :** `app/core/bluetooth.py`

Diffusion d'un événement vers l'interface (branché sur socketio.emit par app.py) et démarrage de la boucle GLib dans un thread, avec abonnement aux signaux BlueZ.

```python
    def _emit(self, name, payload):
        if self.on_event:
            try:
                self.on_event(name, payload)
            except Exception as exc:
                log.debug("emit %s: %s", name, exc)

    def _start_loop(self):
    …
```

## BTH-07

**Fichier :** `app/core/bluetooth.py`

Enregistrement de l'agent auprès de BlueZ comme agent par défaut. Relancé automatiquement si BlueZ redémarre ou n'était pas prêt au démarrage.

```python
    def _register_agent(self):
        try:
            if self._agent is None:
                self._agent = _Agent(self._bus, self)
            mgr = dbus.Interface(self._bus.get_object(BLUEZ, "/org/bluez"), IFACE_AGENT_MGR)
            mgr.RegisterAgent(AGENT_PATH, "KeyboardDisplay")
            mgr.RequestDefaultAgent(AGENT_PATH)
            self._agent_ok = True
    …
```

## BTH-08

**Fichier :** `app/core/bluetooth.py`

Accès aux objets BlueZ : détection de l'adaptateur (premier trouvé, pas de hci0 codé en dur), propriétés, recherche d'un appareil par adresse MAC, appels asynchrones dont le résultat revient par événement.

```python
    def _objects(self) -> dict:
        om = dbus.Interface(self._bus.get_object(BLUEZ, "/"), IFACE_OM)
        return om.GetManagedObjects()

    def _adapter(self):
        if self._adapter_path is None:
            for path, ifaces in self._objects().items():
                if IFACE_ADAPTER in ifaces:
    …
```

## BTH-09

**Fichier :** `app/core/bluetooth.py`

Réaction aux signaux BlueZ : redémarrage du service, appareil ajouté ou retiré, changement de propriétés (RSSI, connexion, alimentation, scan).

```python
    def _on_owner(self, name, old, new):
        self._adapter_path = None
        self._agent_ok = False
        if new:
            GLib.timeout_add_seconds(1, lambda: (self._register_agent(), False)[1])
        self._emit("bt_status", self.status())

    def _on_added(self, path, ifaces):
    …
```

## BTH-10

**Fichier :** `app/core/bluetooth.py`

File d'attente d'une demande de l'agent : une seule à la fois, expiration après 30 s, réponse de l'utilisateur renvoyée à BlueZ dans la boucle GLib.

```python
    def _agent_request(self, kind, device_path, reply, error, extra):
        with self._lock:
            if self._pending:
                self._pending["error"](_Canceled("Remplacée par une nouvelle demande"))
            req_id = f"{int(time.time() * 1000)}"
            self._pending = {"id": req_id, "kind": kind, "reply": reply, "error": error}
        GLib.timeout_add_seconds(AGENT_TIMEOUT, self._agent_expire, req_id)
        payload = {"id": req_id, "kind": kind, "device": self._addr(device_path),
    …
```

## BTH-11

**Fichier :** `app/core/bluetooth.py`

État complet du Bluetooth pour l'interface (rfkill, adaptateur, alimentation, scan, problème détecté avec l'action proposée), déblocage rfkill et allumage de l'adaptateur.

```python
    def status(self) -> dict:
        rf = rfkill_state()
        st = {"simulation": self._sim, "rfkill": rf, "adapter": None,
              "powered": False, "scanning": self._scanning, "issue": None}
        if self._sim:
            st.update(powered=self._sim_power, adapter="hci0 (simulation)")
            return st
        if rf["hard"]:
    …
```

## BTH-12

**Fichier :** `app/core/bluetooth.py`

Scan des appareils : filtre BR/EDR + LE, démarrage, envoi des appareils déjà connus, arrêt automatique au bout de 30 s.

```python
    def start_scan(self, duration: int = 30) -> dict:
        if self._sim:
            if self._scanning:
                return {"ok": False, "error": ERRORS["org.bluez.Error.InProgress"]}
            self._scanning = True
            threading.Thread(target=self._sim_scan, args=(duration,), daemon=True).start()
            return {"ok": True, "scanning": True}
        try:
    …
```

## BTH-13

**Fichier :** `app/core/bluetooth.py`

Actions sur un appareil : jumelage asynchrone (puis approbation automatique), connexion, déconnexion, approbation, suppression.

```python
    def pair(self, mac: str) -> dict:
        if self._sim:
            return self._sim_set(mac, "bt_pair_result", paired=True, trusted=True)
        try:
            path = self._device_path(mac)
            if self._scanning:
                self.stop_scan()
```

## BTH-14

**Fichier :** `app/core/bluetooth.py`

Envoi de données par socket RFCOMM (canal 1 à 30, 4 Ko maximum).

```python
    def send_data(self, mac: str, data: str, channel: int = 1) -> dict:
        payload = data.encode("utf-8")
        if not payload or len(payload) > 4096:
            return {"ok": False, "error": "Message vide ou trop long (4 Ko max)"}
        if not 1 <= channel <= 30:
            return {"ok": False, "error": "Canal RFCOMM invalide (1 à 30)"}
        if self._sim:
            return {"ok": True, "bytes_sent": len(payload)}
    …
```

## BTH-15

**Fichier :** `app/core/bluetooth.py`

Listes des appareils connus et jumelés, et instantané envoyé à la connexion WebSocket.

```python
    def list_devices(self) -> list[dict]:
        if self._sim:
            return list(self._sim_devices)
        try:
            return [_dev_dict(p, i[IFACE_DEVICE]) for p, i in self._objects().items() if IFACE_DEVICE in i]
        except Exception as exc:
            log.debug("list_devices: %s", exc)
            return []
    …
```

## BTH-16

**Fichier :** `app/core/bluetooth.py`

Mode simulation (hors Raspberry Pi ou sans dbus) : appareils fictifs et scan simulé.

```python
    def _init_sim(self):
        self._sim_power = True
        self._sim_devices = [
            {"path": "/sim/dev_01", "address": "AA:BB:CC:DD:EE:01", "name": "Casque audio",
             "paired": True, "connected": False, "trusted": True, "rssi": -55, "icon": "audio-headphones"},
            {"path": "/sim/dev_02", "address": "AA:BB:CC:DD:EE:02", "name": "Souris",
             "paired": True, "connected": True, "trusted": True, "rssi": -42, "icon": "input-mouse"},
        ]
    …
```

## BTJ-01

**Fichier :** `app/static/js/bluetooth.js`

Icônes par type d'appareil (champ Icon de BlueZ), échappement HTML, barres de signal RSSI, pied de modale et appels HTTP.

```javascript
  const ICONS = {
    'audio-headphones': '🎧', 'audio-headset': '🎧', 'audio-speakers': '🔊',
    'audio-card': '🔊', 'input-mouse': '🖱', 'input-keyboard': '⌨',
    'input-gaming': '🎮', 'input-tablet': '✍', 'phone': '📱', 'computer': '💻',
  };

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    …
```

## BTJ-02

**Fichier :** `app/static/js/bluetooth.js`

Affichage de l'état : interrupteur d'alimentation, bandeau de problème avec bouton d'action (Débloquer / Allumer), bouton de scan.

```javascript
  function applyStatus(st) {
    status = st || {};
    const toggle = $('bt-power-toggle');
    if (toggle) toggle.checked = !!status.powered;

    const box = $('bt-issue');
    const btn = $('bt-issue-btn');
    const issue = status.issue;
    …
```

## BTJ-03

**Fichier :** `app/static/js/bluetooth.js`

Démarrage et arrêt du scan, fusion des appareils reçus en temps réel.

```javascript
  async function toggleScan() {
    if (status.scanning) {
      await call('/api/bluetooth/scan/stop', {});
      status.scanning = false;
      applyStatus(status);
      return;
    }
    const r = await call('/api/bluetooth/scan/start', {});
    …
```

## BTJ-04

**Fichier :** `app/static/js/bluetooth.js`

Actions sur un appareil (jumeler, connecter, déconnecter, approuver, oublier) et traitement des résultats asynchrones.

```javascript
  async function action(name, mac, label) {
    setFooter(`${label}…`);
    const r = await call(`/api/bluetooth/${name}/${encodeURIComponent(mac)}`, {});
    if (!r.ok) return setFooter(r.error, 'bad');
    if (!r.pending) {
      setFooter('OK', 'ok');
      loadDevices();
    }
    …
```

## BTJ-05

**Fichier :** `app/static/js/bluetooth.js`

Fenêtre de l'agent de jumelage : confirmation de code, autorisation, saisie de PIN ou de clé, code à taper sur un clavier.

```javascript
  function onAgentRequest(req) {
    agentReq = req;
    const who = esc(req.name || req.device);
    const titles = {
      confirm:   `Le code ci-dessous s’affiche-t-il aussi sur <b>${who}</b> ?`,
      authorize: `Autoriser <b>${who}</b> à se connecter ?`,
      pin:       `Saisissez le code PIN de <b>${who}</b> :`,
      passkey:   `Saisissez la clé à 6 chiffres affichée sur <b>${who}</b> :`,
    …
```

## BTJ-06

**Fichier :** `app/static/js/bluetooth.js`

Envoi de données RFCOMM vers l'appareil sélectionné, avec journal.

```javascript
  async function sendData() {
    if (!target) return setFooter('Sélectionnez d’abord un appareil connecté', 'bad');
    const input = $('bt-send-input');
    const message = input.value;
    if (!message.trim()) return;
    const channel = parseInt($('bt-send-channel').value, 10) || 1;
    const r = await call('/api/bluetooth/send', { address: target, message, channel });
    log(r.ok ? `✓ ${r.bytes_sent} octets envoyés à ${target}` : `✗ ${r.error}`);
    …
```

## BTJ-07

**Fichier :** `app/static/js/bluetooth.js`

Rendu des listes d'appareils détectés (triés par signal) et jumelés.

```javascript
  function row(d) {
    const btns = [];
    const m = esc(d.address);
    if (!d.paired) {
      btns.push(`<button class="bt-action bt-action--blue" onclick="BT.pair('${m}')">Jumeler</button>`);
    } else if (d.connected) {
      btns.push(`<button class="bt-action bt-action--blue" onclick="BT.selectForSend('${m}')">Données</button>`);
      btns.push(`<button class="bt-action bt-action--red" onclick="BT.disconnect('${m}')">Déconnecter</button>`);
    …
```

## BTJ-08

**Fichier :** `app/static/js/bluetooth.js`

Abonnement aux événements WebSocket du module Bluetooth.

```javascript
  function bind(socket) {
    socket.on('bt_status',          applyStatus);
    socket.on('bt_device_found',    upsert);
    socket.on('bt_device_update',   upsert);
    socket.on('bt_device_removed',  () => loadDevices());
    socket.on('bt_pair_result',     onResult('pair'));
    socket.on('bt_connect_result',  onResult('connect'));
    socket.on('bt_agent_request',   onAgentRequest);
    …
```
## SYS-02

**Fichier :** `app/app.py`

Salle Socket.IO réservée aux clients connectés. Le gestionnaire de connexion refuse les clients sans session et ajoute les autres à cette salle ; tous les événements temps réel (métriques, GPIO, Bluetooth) ne sont envoyés qu'à elle. `manage_session=False` laisse Flask gérer la session (évite une incompatibilité Flask 3 / Flask-SocketIO 5.3).

```python
AUTH_ROOM = "authenticated"
bt.on_event = lambda name, payload: socketio.emit(name, payload, to=AUTH_ROOM)
```

## APP-01

**Fichier :** `app/static/js/app.js`

Enveloppe les gestionnaires d'événements Socket.IO : une erreur dans un widget est journalisée sans bloquer le client. Avant ce correctif, une erreur de jauge pendant le premier instantané empêchait l'événement `connect` et le badge restait sur « Connexion… ».

```javascript
function safe(fn) {
  return (...args) => {
    try { fn(...args); } catch (err) { console.error('NeoBerry :', err); }
  };
}
```

## AUT-01

**Fichier :** `app/core/auth.py`

Réglages d'authentification lus dans l'environnement : mode production (désactive le fallback dev), service PAM utilisé, groupe autorisé.

```python
_PRODUCTION = os.environ.get("NEOBERRY_ENV", "") == "production"
_PAM_SERVICE = os.environ.get("NEOBERRY_PAM_SERVICE", "login")
_ALLOWED_GROUP = os.environ.get("NEOBERRY_GROUP", "").strip()
```

## AUT-02

**Fichier :** `app/core/auth.py`

Vérifie que le compte appartient au groupe autorisé (membre secondaire ou groupe principal). Sans groupe configuré, tout compte valide est accepté.

```python
def _in_allowed_group(username: str) -> bool:
    if not _ALLOWED_GROUP:
        return True
```

## AUT-03

**Fichier :** `app/core/auth.py`

Texte d'aide « Mode développement » affiché sur la page de connexion, seulement si PAM est absent et hors production.

```python
def dev_hint() -> str | None:
    if _HAS_PAM or _PRODUCTION:
        return None
```

## SYS-01

**Fichier :** `app/app.py`

Exécute une commande root via `sudo -n` avec un chemin absolu, pour correspondre exactement aux règles du fichier sudoers. Retourne le succès et le message d'erreur.

```python
def _sudo(*cmd, timeout=15):
    r = subprocess.run(["sudo", "-n", *cmd], capture_output=True, text=True, timeout=timeout)
```

## PKG-01

**Fichier :** `packaging/files/neoberry.service`

Service systemd du paquet : utilisateur `neoberry`, configuration `/etc/neoberry/neoberry.env`, Gunicorn en worker `gthread`, `/home` inaccessible et `/tmp` privé.

## PKG-02

**Fichier :** `packaging/files/sudoers` → `/etc/sudoers.d/neoberry-service`

Liste fermée des commandes root autorisées au service : redémarrage, arrêt, mise à jour apt, déblocage rfkill, gestion de son propre service.

## PKG-03

**Fichier :** `packaging/files/pam` → `/etc/pam.d/neoberry`

Service PAM dédié : authentification et validité du compte uniquement (pas de session ni de message du jour comme avec `login`).

## PKG-04

**Fichier :** `packaging/files/neoberry` → `/usr/bin/neoberry`

Commande d'administration : start, stop, restart, status, logs, enable, disable, adduser, url, version.

## PKG-05

**Fichier :** `packaging/DEBIAN/config`

Questions debconf : compte autorisé (proposé : l'utilisateur qui lance `sudo apt`, sinon l'UID 1000), démarrage automatique, port.

## PKG-06

**Fichier :** `packaging/DEBIAN/postinst`

Configuration à l'installation : utilisateur système et groupes matériels, groupe `neoberry-users`, fichier de configuration créé une seule fois, vérification du sudoers, mise de côté de l'ancien service, démarrage automatique appliqué à la première installation seulement.

## PKG-07

**Fichier :** `packaging/DEBIAN/prerm`

Arrête et désactive le service à la désinstallation.

## PKG-08

**Fichier :** `packaging/DEBIAN/postrm`

À la purge : supprime la configuration, l'utilisateur `neoberry`, le groupe `neoberry-users` et les réponses debconf.

## PKG-09

**Fichier :** `packaging/build-deb.sh`

Assemble l'arborescence du paquet et construit `dist/neoberry_<VERSION>_all.deb` avec `dpkg-deb`.

## HWD-01

**Fichier :** `app/core/hardware.py`

Tables de décodage du code de révision Raspberry Pi : type de carte, SoC, mémoire, fabricant ; modèles avec radio intégrée ou Ethernet ; anciens codes Pi 1 (révision du connecteur).

```python
TYPES = {
    0x00: "A", 0x01: "B", 0x02: "A+", 0x03: "B+", 0x04: "2B", 0x06: "CM1",
    0x08: "3B", 0x09: "Zero", 0x0A: "CM3", 0x0C: "Zero W", 0x0D: "3B+",
    0x0E: "3A+", 0x10: "CM3+", 0x11: "4B", 0x12: "Zero 2 W", 0x13: "400",
    0x14: "CM4", 0x15: "CM4S", 0x17: "5", 0x18: "CM5", 0x19: "500", 0x1A: "CM5 Lite",
}
PROCESSORS = {0: "BCM2835", 1: "BCM2836", 2: "BCM2837", 3: "BCM2711", 4: "BCM2712"}
MEMORY_MB = {0: 256, 1: 512, 2: 1024, 3: 2048, 4: 4096, 5: 8192, 6: 16384}
    …
```

## HWD-02

**Fichier :** `app/core/hardware.py`

Broches BCM disponibles selon le connecteur : 40 broches (GPIO 2 à 27) ou 26 broches des Pi 1 A/B, différentes entre la révision 1 et la révision 2.

```python
PINS_40 = list(range(2, 28))
PINS_26_REV1 = [0, 1, 4, 7, 8, 9, 10, 11, 14, 15, 17, 18, 21, 22, 23, 24, 25]
PINS_26_REV2 = [2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 17, 18, 22, 23, 24, 25, 27]


def _read(path: str) -> str | None:
    try:
        return Path(path).read_text(errors="ignore").replace("\x00", "").strip()
    …
```

## HWD-03

**Fichier :** `app/core/hardware.py`

Décodage du champ Revision de /proc/cpuinfo (nouveau format avec le bit 23, ou ancien format Pi 1) et description de la carte, mise en cache : modèle, broches, radio attendue, modèle lent (BCM2835), Pi 5.

```python
def decode_revision(code: str) -> dict:
    code = (code or "").strip().lower()
    if not code:
        return {}
    try:
        value = int(code, 16)
    except ValueError:
        return {}
    …
```

## HWD-04

**Fichier :** `app/core/hardware.py`

Versions du firmware et de l'EEPROM (Pi 4 et 5) via vcgencmd, et architecture du noyau et du système (32 ou 64 bits).

```python
@lru_cache(maxsize=1)
def firmware() -> dict:
    out = {"firmware": None, "bootloader": None}
    version = _run("vcgencmd", "version")
    if version:
        lines = version.splitlines()
        out["firmware"] = lines[0] if lines else None
    boot = _run("vcgencmd", "bootloader_version")
    …
```

## HWD-05

**Fichier :** `app/core/hardware.py`

Mesures propres au Pi 5 : tension d'entrée 5 V lue sur le PMIC et vitesse du ventilateur officiel.

```python
def input_voltage() -> float | None:
    out = _run("vcgencmd", "pmic_read_adc", "EXT5V_V")
    if not out:
        return None
    match = re.search(r"=([\d.]+)V", out)
    return round(float(match.group(1)), 3) if match else None
```

## HWD-06

**Fichier :** `app/core/hardware.py`

Broches réservées par les interfaces activées dans le noyau : I²C (/dev/i2c-1), SPI (/dev/spidev0.*), UART (/dev/serial0), 1-Wire.

```python
def reserved_pins() -> dict:
    reserved = {}
    if glob.glob("/dev/i2c-1"):
        reserved.update({2: "I²C", 3: "I²C"})
    if glob.glob("/dev/spidev0.*"):
        reserved.update({7: "SPI", 8: "SPI", 9: "SPI", 10: "SPI", 11: "SPI"})
    if os.path.exists("/dev/serial0"):
        reserved.update({14: "UART", 15: "UART"})
    …
```

## GPI-01

**Fichier :** `app/core/gpio.py`

Chargement de RPi.GPIO (ou de rpi-lgpio, compatible Pi 5). lgpio crée un fichier de notification dans le dossier courant : LG_WD pointe vers un dossier accessible en écriture.

```python
if "LG_WD" not in os.environ:
    _wd = "/var/lib/neoberry" if os.access("/var/lib/neoberry", os.W_OK) else tempfile.gettempdir()
    os.environ["LG_WD"] = _wd if not os.access(os.getcwd(), os.W_OK) else os.getcwd()
try:
    import RPi.GPIO as _GPIO
    _GPIO.setmode(_GPIO.BCM)
    _GPIO.setwarnings(False)
    _HAS_GPIO = True
    …
```

## GPI-02

**Fichier :** `app/core/gpio.py`

Broches indisponibles : réservées par une interface du noyau ou configurées en fonction alternative. Toute action sur une broche inexistante ou réservée est refusée.

```python
    def _reserved(self) -> dict[int, str]:
        reserved = {p: name for p, name in hardware.reserved_pins().items() if p in self.pins}
        if _HAS_GPIO and hasattr(_GPIO, "gpio_function"):
            for pin in self.pins:
                if self._mode[pin] != "free" or pin in reserved:
                    continue
                try:
                    func = _GPIO.gpio_function(pin)
    …
```

## GPI-03

**Fichier :** `app/core/gpio.py`

Changement de mode et pilotage d'une sortie. Une broche n'est configurée qu'à sa première utilisation : NeoBerry ne touche plus à toutes les broches au démarrage.

```python
    def set_mode(self, pin: int, mode: str) -> dict:
        if mode not in MODES:
            return {"ok": False, "error": "Mode inconnu"}
        error = self._check(pin)
        if error:
            return {"ok": False, "error": error}
        with self._lock:
            if _HAS_GPIO:
    …
```

## GPI-04

**Fichier :** `app/core/gpio.py`

Lecture des broches en entrée (envoyée avec les métriques) et instantané complet de la grille.

```python
    def read_inputs(self) -> dict[int, bool]:
        out = {}
        for pin, mode in self._mode.items():
            if mode != "input":
                continue
            if _HAS_GPIO:
                try:
                    self._state[pin] = bool(_GPIO.input(pin))
    …
```

## GPJ-01

**Fichier :** `app/static/js/widgets/gpio.js`

Rendu de la grille GPIO à partir des broches envoyées par le serveur (26 ou 40), avec l'état libre / sortie / entrée / réservée.

```javascript
  function title(pin, p) {
    if (p.reserved) return `GPIO ${pin} — utilisée par ${p.reserved}`;
    const mode = { free: 'libre', output: 'sortie', input: 'entrée' }[p.mode] || p.mode;
    return `GPIO ${pin} — ${mode} · clic droit ou appui long : entrée/sortie`;
  }

  function classes(p) {
    return ['pin-btn',
    …
```

## GPJ-02

**Fichier :** `app/static/js/widgets/gpio.js`

Clic : bascule d'une sortie (mise à jour immédiate, annulée en cas d'erreur). Clic droit ou appui long : entrée ↔ sortie.

```javascript
  async function toggle(pin) {
    const p = pins[pin];
    if (!p || p.reserved || p.mode === 'input') return;
    const next = !p.state;
    p.state = next;
    update(pin);
    const r = await App.api(`/api/gpio/${pin}`, 'POST', { state: next });
    if (!r.ok) {
    …
```

## GPJ-03

**Fichier :** `app/static/js/widgets/gpio.js`

Application de l'instantané, des changements d'état diffusés et des lectures d'entrées.

```javascript
  function applySnapshot(data) {
    pins = {};
    order = Object.keys(data.pins || {}).map(Number).sort((a, b) => a - b);
    order.forEach(pin => { pins[pin] = data.pins[pin]; });
    render();
    const badge = $('gpio-sim-badge');
    if (badge) badge.style.display = data.simulation ? 'inline-flex' : 'none';
    const hdr = $('gpio-header');
    …
```

## SYS-06

**Fichier :** `app/core/system.py`

Calcul du CPU par processus en réutilisant les objets psutil d'un passage à l'autre (sinon la valeur vaut toujours 0).

```python
    def top_processes(self, n=5):
        if not _HAS_PSUTIL:
            return []
        procs, alive = [], set()
        for pid in psutil.pids():
            alive.add(pid)
            proc = self._procs.get(pid)
            try:
    …
```

## SYS-03

**Fichier :** `app/core/system.py`

Top processus recalculé toutes les 10 s seulement (2 s tant que la liste est vide), pour ménager les modèles mono-cœur.

```python
    def _top_cached(self):
        now = time.time()
        if now - self._top_at >= (self.TOP_EVERY if self._top else 2):
            self._top = self.top_processes()
            self._top_at = now
        return self._top

    def snapshot(self):
    …
```

## SYS-04

**Fichier :** `app/app.py`

Configuration de la session et de la sécurité : cookies HttpOnly, SameSite=Lax, Secure si HTTPS, durée de 12 h ; contrôle CSRF avant chaque requête, en-têtes de sécurité après.

```python
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.environ.get("NEOBERRY_CERT")),
    PERMANENT_SESSION_LIFETIME=12 * 3600,
)
app.before_request(check_csrf)
app.after_request(security_headers)
    …
```

## SYS-05

**Fichier :** `app/app.py`

Boucle d'envoi des métriques à l'intervalle réglé ; aucun calcul quand aucun client connecté n'écoute.

```python
_clients = {"n": 0}
_clients_lock = threading.Lock()

def _push_loop():
    while True:
        time.sleep(settings.get("interval"))
        if _clients["n"] <= 0:
            continue
    …
```

## NET-01

**Fichier :** `app/core/network.py`

Test de connexion à Internet mis en cache 30 s, avec fermeture du socket (l'ancien code fixait un délai global et laissait un socket ouvert à chaque passage).

```python
    def internet_reachable(self, host: str = "1.1.1.1", port: int = 53) -> bool:
        now = time.time()
        if now - self._net_at < 30:
            return self._net_ok
        try:
            with socket.create_connection((host, port), timeout=1):
                self._net_ok = True
        except OSError:
    …
```

## NET-02

**Fichier :** `app/core/network.py`

Signal Wi-Fi par interface depuis /proc/net/wireless et nom du réseau via « iw », mis en cache 60 s.

```python
    def wifi(self) -> list[dict]:
        out = []
        try:
            lines = open("/proc/net/wireless").read().splitlines()[2:]
        except OSError:
            return out
        for line in lines:
            parts = line.split()
    …
```

## NTJ-01

**Fichier :** `app/static/js/widgets/network.js`

Échappement HTML et barres de signal Wi-Fi du widget Réseau.

```javascript
  function _esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  function _bars(dbm) {
    const n = dbm >= -55 ? 4 : dbm >= -67 ? 3 : dbm >= -78 ? 2 : 1;
    return '▂▄▆█'.slice(0, n).padEnd(4, '·');
  }
    …
```

## CFG-01

**Fichier :** `app/core/settings.py`

Réglages persistants dans /var/lib/neoberry/settings.json (ou app/data en développement). Intervalle par défaut : 5 s sur les modèles mono-cœur, 2 s sinon.

```python
_SYSTEM_DIR = Path("/var/lib/neoberry")
DATA_DIR = Path(os.environ.get("NEOBERRY_DATA") or
                (_SYSTEM_DIR if os.access(_SYSTEM_DIR, os.W_OK) else Path(__file__).resolve().parent.parent / "data"))
FILE = DATA_DIR / "settings.json"
LIMITS = {"interval": (1, 30)}


class Settings:
    …
```

## CFG-02

**Fichier :** `app/core/settings.py`

Validation (entier dans les bornes) et enregistrement atomique des réglages.

```python
    def update(self, values: dict) -> dict:
        clean = {}
        for key, (low, high) in LIMITS.items():
            if key not in values:
                continue
            try:
                value = int(values[key])
            except (TypeError, ValueError):
    …
```

## SEC-01

**Fichier :** `app/core/security.py`

Jeton CSRF par session, vérifié sur toute requête qui modifie un état (en-tête X-CSRF-Token ou champ de formulaire). Les échanges Socket.IO sont exclus : ils sont protégés par la session et la politique d'origine.

```python
def csrf_token() -> str:
    token = session.get(CSRF_FIELD)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_FIELD] = token
    return token
```

## SEC-02

**Fichier :** `app/core/security.py`

En-têtes de sécurité : CSP limitée à l'origine du Pi, interdiction d'affichage en cadre, nosniff, Referrer-Policy, Permissions-Policy, HSTS en HTTPS. Les scripts sont limités aux fichiers du Pi (`script-src 'self'`) : aucun script ni gestionnaire d'événement en ligne n'est exécuté, ce qui bloque l'essentiel des attaques XSS. `style-src` garde `'unsafe-inline'` pour les attributs `style` des widgets.

```python
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
       "base-uri 'self'; form-action 'self'; frame-ancestors 'none'")


def security_headers(response):
    response.headers.setdefault("Content-Security-Policy", CSP)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    …
```

## SEC-03

**Fichier :** `app/core/security.py`

Anti-brute-force : 5 échecs en 5 minutes depuis une même adresse bloquent les connexions de cette adresse pendant 5 minutes. Un succès remet le compteur à zéro.

```python
class LoginThrottle:
    MAX_FAILURES = 5
    WINDOW = 300
    LOCK = 300

    def __init__(self):
        self._lock = threading.Lock()
        self._fails: dict[str, list[float]] = {}
    …
```

## APP-02

**Fichier :** `app/static/js/app.js`

Ajout automatique de l'en-tête X-CSRF-Token à toute requête fetch non GET vers le Pi, à partir de la balise meta de la page.

```javascript
(() => {
  const meta = document.querySelector('meta[name="csrf-token"]');
  const token = meta ? meta.content : '';
  const native = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    const method = (init.method || 'GET').toUpperCase();
    const url = typeof input === 'string' ? input : input.url;
    const sameOrigin = url.startsWith('/') || url.startsWith(location.origin);
    …
```

## APP-03

**Fichier :** `app/static/js/app.js`

Sélecteur d'intervalle de rafraîchissement de la barre du haut : lecture et enregistrement via /api/settings.

```javascript
  async function initInterval() {
    const sel = document.getElementById('refresh-interval');
    if (!sel) return;
    try {
      const s = await api('/api/settings', 'GET');
      if (s.interval) {
        if (![...sel.options].some(o => +o.value === s.interval)) sel.add(new Option(`${s.interval} s`, s.interval));
        sel.value = String(s.interval);
    …
```

## DOC-01

**Fichier :** `packaging/files/neoberry-doctor`

Diagnostic — carte : modèle, SoC, mémoire, connecteur, architecture.

```python
def check_board():
    section("Carte")
    b = hardware.summary()
    if not b["is_pi"]:
        mark("warn", f"Pas un Raspberry Pi ({b['model']}) : GPIO et vcgencmd en simulation")
        return b
    ram = f"{b['ram_mb']} Mo" if b["ram_mb"] else "?"
    mark("info", f"{b['model']} — {b['soc']}, {ram}, connecteur {b['header']} broches")
    …
```

## DOC-02

**Fichier :** `packaging/files/neoberry-doctor`

Diagnostic — version de Python et modules requis ou optionnels, avec le paquet apt à installer.

```python
def check_python(board):
    section("Python et dépendances")
    v = sys.version_info
    if v >= (3, 11):
        mark("ok", f"Python {v.major}.{v.minor}")
    else:
        mark("fail", f"Python {v.major}.{v.minor} (3.11 minimum)", "Raspberry Pi OS Bookworm ou plus récent requis")
    required = {"flask": "python3-flask", "flask_login": "python3-flask-login",
    …
```

## DOC-03

**Fichier :** `packaging/files/neoberry-doctor`

Diagnostic — compte de service : groupes video, gpio, bluetooth, shadow ; comptes autorisés ; PAM ; validité du sudoers ; ancien sudoers encore présent.

```python
def check_account():
    section("Compte de service et droits")
    try:
        pw = pwd.getpwnam(SERVICE_USER)
    except KeyError:
        mark("fail", "Utilisateur neoberry absent", "réinstallez le paquet neoberry")
        return
    member_of = {g.gr_name for g in grp.getgrall() if SERVICE_USER in g.gr_mem}
    …
```

## DOC-04

**Fichier :** `packaging/files/neoberry-doctor`

Diagnostic — configuration : droits du fichier, clé de session, mode production, HTTPS.

```python
def check_config():
    section("Configuration")
    if not ENV_FILE.exists():
        mark("fail", f"{ENV_FILE} absent", "sudo dpkg-reconfigure neoberry")
        return {}
    st = ENV_FILE.stat()
    if stat.S_IMODE(st.st_mode) & 0o007:
        mark("fail", f"{ENV_FILE} lisible par tous", f"sudo chmod 640 {ENV_FILE}")
    …
```

## DOC-05

**Fichier :** `packaging/files/neoberry-doctor`

Diagnostic — vcgencmd accessible au service, sous-tension en cours ou depuis le démarrage, tension d'entrée du Pi 5.

```python
def check_firmware(board):
    section("Mesures matérielles (vcgencmd)")
    if not board["is_pi"]:
        mark("info", "Ignoré hors Raspberry Pi")
        return
    if not shutil.which("vcgencmd"):
        mark("warn", "vcgencmd absent : pas de throttling, tension ni fréquence fiables",
             "sudo apt install raspi-utils")
    …
```

## DOC-06

**Fichier :** `packaging/files/neoberry-doctor`

Diagnostic — Bluetooth : adaptateur attendu selon le modèle, rfkill, service bluetooth, état de hci0.

```python
def check_bluetooth(board):
    section("Bluetooth")
    adapters = sorted(p.name for p in Path("/sys/class/bluetooth").glob("hci*")) if Path("/sys/class/bluetooth").exists() else []
    if not adapters:
        if board["expects_radio"]:
            mark("fail", "Aucun adaptateur alors que ce modèle a du Bluetooth intégré",
                 "dmesg | grep -i -E 'bluetooth|hci0' ; sudo apt install --reinstall pi-bluetooth")
        else:
    …
```

## DOC-07

**Fichier :** `packaging/files/neoberry-doctor`

Diagnostic — service systemd actif, démarrage automatique, ancien service qui masquerait celui du paquet, port à l'écoute.

```python
def check_service(env):
    section("Service")
    if not Path("/run/systemd/system").exists():
        mark("warn", "systemd n'est pas le système d'init : service non géré ici")
        return
    _, active = run("systemctl", "is-active", "neoberry")
    _, enabled = run("systemctl", "is-enabled", "neoberry")
    mark("ok" if active == "active" else "fail", f"neoberry : {active or 'inconnu'}",
    …
```

## PKG-10

**Fichier :** `packaging/files/gunicorn.conf.py`

Configuration Gunicorn lue par le service : adresse d'écoute, worker gthread, et certificat HTTPS si NEOBERRY_CERT et NEOBERRY_KEY existent.

```python
bind = os.environ.get("NEOBERRY_BIND", "0.0.0.0:5000")
worker_class = "gthread"
workers = 1
threads = int(os.environ.get("NEOBERRY_THREADS", "8"))
timeout = 120
loglevel = "warning"
chdir = "/usr/lib/neoberry/app"
```

## APP-04

**Fichier :** `app/static/js/app.js`

Gestionnaire d'événements unique pour toute l'interface : les boutons portent un attribut `data-action` (et `data-arg` / `data-mac`) au lieu d'un `onclick`, ce qui permet une CSP sans `'unsafe-inline'`. Gère aussi la fermeture de la fenêtre Bluetooth par clic à l'extérieur ou touche Échap.

```javascript
document.addEventListener('click', e => {
  const el = e.target.closest('[data-action]');
  if (el && clicks[el.dataset.action]) {
    e.preventDefault();
    clicks[el.dataset.action](el);
    return;
  }
```
