# Références du code

Chaque bloc de code est repéré par un code `[MOD-NN]`. Ce fichier donne sa définition et un extrait du code d'origine.

| Préfixe | Module |
|---|---|
| BTH | `app/core/bluetooth.py` — Bluetooth côté serveur |
| BTJ | `app/static/js/bluetooth.js` — Bluetooth côté interface |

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
