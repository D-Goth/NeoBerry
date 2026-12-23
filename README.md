# NeoBerry v2 — Dashboard Raspberry Pi

[![NeoBerry](https://img.shields.io/badge/🍓-NeoBerry_v2-red)](https://github.com/D-Goth/NeoBerry)
[![Python](https://img.shields.io/badge/python-3.11+-blue)](https://python.org)
[![Flask](https://img.shields.io/badge/flask-3.1+-lightgrey)](https://flask.palletsprojects.com)
[![SocketIO](https://img.shields.io/badge/flask--socketio-5.3+-yellow)](https://flask-socketio.readthedocs.io)
[![Bluetooth](https://img.shields.io/badge/Bluetooth-BlueZ%2FdBus-0059cc)](https://www.bluez.org)
[![GPIO](https://img.shields.io/badge/RPi-GPIO-brightgreen)](https://pypi.org/project/RPi.GPIO)
[![Licence](https://img.shields.io/badge/licence-CC%20BY--NC%204.0-green)](LICENSE)

> Interface web pour surveiller et contrôler un Raspberry Pi en temps réel.
> Dashboard drag-and-drop · Bluetooth complet · WebSocket natif · Mode simulation intégré.

---

## 🚀 Installation (paquet Debian)

Téléchargez `neoberry_X.Y.Z_all.deb` depuis la page [Releases](https://github.com/D-Goth/NeoBerry/releases), puis :

```bash
sudo apt install ./neoberry_*_all.deb
```

apt installe toutes les dépendances. L'installation vous demande :
- le **compte Linux autorisé** à se connecter (ajouté au groupe `neoberry-users`) ;
- si NeoBerry doit **démarrer au boot** ;
- le **port** de l'interface (5000 par défaut).

Accès : `http://<IP_DU_PI>:5000`, avec votre **compte Linux** (PAM).

Compatible Raspberry Pi OS / Debian 12+ / Ubuntu 24.04+ (arm64, armhf, x86).

### Mettre à jour

```bash
sudo apt install ./neoberry_<nouvelle-version>_all.deb
```

Votre configuration (`/etc/neoberry/neoberry.env`) et votre choix de démarrage automatique sont conservés.

### Venir d'une installation par `install_neoberry.sh`

Le paquet met l'ancien service de côté (`/etc/systemd/system/neoberry.service.pre-deb`). Après vérification, vous pouvez supprimer l'ancien dossier `~/NeoBerry`, son `venv` et le fichier `/etc/sudoers.d/neoberry`, qui ne servent plus.

### Désinstaller

```bash
sudo apt remove neoberry   # garde la configuration
sudo apt purge neoberry    # supprime aussi la configuration
```

### Construire le paquet soi-même

```bash
git clone https://github.com/D-Goth/NeoBerry.git
cd NeoBerry
packaging/build-deb.sh      # → dist/neoberry_X.Y.Z_all.deb
```

---

## 🍓 Compatibilité des modèles

NeoBerry détecte le modèle au démarrage et adapte la grille GPIO et les mesures disponibles. Un seul paquet sert pour tous les modèles (32 et 64 bits). Système requis : Raspberry Pi OS **Bookworm ou plus récent** (Python 3.11).

| Modèle | Connecteur | Bluetooth / Wi-Fi | Mesures en plus | Rafraîchissement par défaut |
|---|---|---|---|---|
| Pi 1 A / B | 26 broches (rév. 1 ou 2) | — | — | 5 s |
| Pi 1 A+ / B+, Pi 2 | 40 broches | — | — | 5 s (Pi 1), 2 s (Pi 2) |
| Zero / **Zero W** | 40 broches | Zero W : oui | Signal Wi-Fi | 5 s |
| Zero 2 W | 40 broches | oui | Signal Wi-Fi | 2 s |
| **3B / 3B+** / 3A+ | 40 broches | oui | — | 2 s |
| **4B** / 400 | 40 broches | oui | EEPROM | 2 s |
| 5 / 500 | 40 broches | oui | Tension d'entrée 5 V, T° PMIC, ventilateur, EEPROM | 2 s |

Les modèles en gras font partie du matériel de test. Le rafraîchissement se règle dans la barre du haut (⟳).

Les broches déjà utilisées par I²C, SPI, UART ou 1-Wire sont verrouillées dans la grille GPIO, pour ne pas perturber le matériel branché. NeoBerry ne configure une broche qu'au moment où vous l'utilisez.

### Diagnostic

```bash
sudo neoberry doctor
```

Vérifie le modèle, les dépendances, les droits du service (groupes `video`, `gpio`, `bluetooth`, `shadow`), le Bluetooth (rfkill, adaptateur), l'alimentation (sous-tension), la configuration et le service. Lancez-le sur chaque Pi après installation.

---

## 🧪 Mode développement (VM / hors Raspberry Pi)

```bash
git clone https://github.com/D-Goth/NeoBerry.git
cd NeoBerry

python3 -m venv venv
source venv/bin/activate
pip install flask flask-login flask-socketio gunicorn psutil python-dotenv requests

bash run_neoberry.sh --dev
```

Accès : `http://localhost:5000`  
Identifiants dev : **admin / neoberry**

> GPIO, Bluetooth et PAM sont automatiquement simulés si non disponibles.  
> Aucune erreur — le mode simulation s'active seul à la détection.

---

## 🔧 Gestion du service

```bash
neoberry start | stop | restart   # Gérer le service
neoberry status                   # État du service
neoberry logs                     # Journaux en direct (Ctrl+C pour quitter)
neoberry enable | disable         # Démarrage automatique au boot
neoberry adduser <utilisateur>    # Autoriser un autre compte Linux
neoberry doctor                   # Diagnostic complet (avec sudo)
neoberry https | http             # Activer / désactiver HTTPS
neoberry url                      # Adresse de l'interface
neoberry version                  # Version installée
```

En développement (sans paquet), `bash run_neoberry.sh --dev` reste disponible.

---

## ✨ Fonctionnalités

### Dashboard
- Widgets **drag-and-drop** et redimensionnables (GridStack.js)
- Layout sauvegardé dans `localStorage`, restauré au rechargement
- Bouton "Reset layout" pour revenir à la disposition par défaut

### GPIO
- Contrôle des **26 pins BCM** (GPIO 2–27)
- **Clic gauche** → bascule HIGH / LOW
- **Clic droit** → bascule mode output / input
- Pins optimisés pour usage **tactile** (tablette, téléphone)
- Badge simulation si RPi.GPIO absent

### Surveillance système
- **4 jauges** doughnut animées — Charge CPU, T° CPU, Charge RAM, T° Carte
- Gradient dynamique : bleu (0%) → vert → jaune → orange → rouge → violet (100%)
- **Fréquence CPU** en MHz (psutil / vcgencmd / sysfs)
- **Swap** utilisé/total avec barre de progression
- **Détection throttling** et sous-tension (vcgencmd, RPi uniquement)
- **Top 5 processus** CPU + RAM avec barres visuelles

### Réseau
- Upload / Download en temps réel
- Liste des interfaces réseau avec IP
- Statut connexion internet

### Stockage
- 3 jauges : capacité disque %, débit écriture, débit lecture
- Même gradient que les jauges système

### Alimentation / Batterie
- Détection automatique : sysfs (UPS HAT) → INA219 (I2C) → PoE HAT → simulation
- Niveau %, tension, courant, puissance
- Icône batterie animée (charge en cours)
- Graphique historique de tension (Chart.js)

### Bluetooth
- Modale dédiée, accessible depuis la topbar
- **Scan** des appareils proches en temps réel (push WebSocket)
- **Pairing** avec trust automatique
- **Connexion / déconnexion**
- **Gestion** de la liste des appareils jumelés
- **Envoi de données** via RFCOMM (Serial Port Profile)
- Indicateur RSSI, icônes par type d'appareil
- Mode simulation avec appareils fictifs

### Contrôles
- **Update RPi** — lance `apt-get upgrade` en arrière-plan (pastille verte)
- **Reboot RPi** — redémarre le Pi (pastille orange)
- **Shutdown RPi** — éteint le Pi (pastille rouge)
- **Restart NeoBerry** — redémarre uniquement le service (pastille cyan)
- Liens **GitHub** et **Black-Lab.fr** avec effet rainbow

### Informations système
- OS, hostname, architecture, uptime, date dernière MAJ

### Authentification
- **PAM** — comptes Linux du système, via le service PAM dédié `/etc/pam.d/neoberry`
- Connexion réservée aux membres du groupe **`neoberry-users`**
- **Fallback dev** — `admin / neoberry`, uniquement hors paquet et si PAM est absent (désactivé en production)

### Sécurité
- Service exécuté par un utilisateur système dédié `neoberry`, jamais par root
- Actions root limitées à une liste fermée de commandes (`/etc/sudoers.d/neoberry-service`)
- WebSocket et API réservés aux sessions connectées
- Jeton CSRF sur toutes les actions, en-têtes de sécurité (CSP stricte sans script en ligne, X-Frame-Options…), cookies `HttpOnly` / `SameSite`
- Blocage de 5 minutes après 5 échecs de connexion depuis une même adresse
- HTTPS en une commande : `sudo neoberry https` (certificat auto-signé)
- Aucune ressource externe : bibliothèques JS et polices embarquées (fonctionne hors ligne)

---

## 🆚 Changements v1 → v2

| | v1 | v2 |
|---|---|---|
| Temps réel | Polling HTTP toutes les 3s | WebSocket push toutes les 2s |
| CSS | 13 fichiers séparés | 1 fichier `main.css` unifié |
| Navigation | Scroll infini | Dashboard drag-and-drop |
| Bluetooth | Toggle + jauge vide | Module complet BlueZ/dbus |
| Stockage | Absent | 3 jauges + débit I/O |
| Surveillance | CPU/RAM/Temp | + Fréquence, Swap, Throttling, Top procs |
| Batterie | Basique | Auto-détection multi-sources + graphique |
| Scripts | `sudo ./script.sh` | `bash script.sh` (auto-sudo) |
| Serveur | Werkzeug / eventlet | Gunicorn gthread (stable) |
| Horloge | Widget page | Topbar avec jours de la semaine |

---

## 📦 Dépendances Python

| Paquet | Rôle |
|---|---|
| Flask | Framework web |
| Flask-SocketIO | WebSocket temps réel |
| flask-login | Gestion sessions |
| gunicorn | Serveur WSGI production (worker: gthread) |
| psutil | Métriques système |
| python-pam | Authentification PAM (optionnel via pip, disponible via apt) |
| python-dotenv | Variables d'environnement |
| RPi.GPIO | GPIO (RPi uniquement, ignoré sinon) |
| requests | Requêtes HTTP |

> ⚠️ **Pas d'eventlet.** NeoBerry v2 utilise le mode `threading` de Flask-SocketIO avec Gunicorn `gthread`. Eventlet cause des erreurs `AssertionError: write() before start_response` — ne pas l'installer.

### Dépendances système (apt)

```bash
# Base
python3 python3-pip python3-venv git

# Bluetooth (BlueZ dbus — non installable via pip)
python3-dbus python3-gi bluetooth bluez bluez-tools

# GPIO
python3-gpiozero

# PAM
libpam0g-dev python3-pam
```

---

## 📁 Structure

```
NeoBerry/
├── VERSION                 ← Version du paquet
├── packaging/              ← Paquet Debian (build-deb.sh, scripts, service, sudoers)
├── docs/REFERENCES.md      ← Codes [MOD-NN] du code source
├── install_neoberry.sh     ← Ancien installateur (remplacé par le .deb)
├── run_neoberry.sh         ← Lancement en mode développement (--dev)
├── requirements.txt
├── DEV_READ.md             ← Guide développeur
└── app/
    ├── app.py              ← Flask + SocketIO + routes REST
    ├── .env.example
    ├── core/
    │   ├── auth.py         ← PAM + fallback dev
    │   ├── battery.py      ← Multi-sources : sysfs / INA219 / PoE / sim
    │   ├── bluetooth.py    ← BlueZ/dbus + simulation
    │   ├── gpio.py         ← RPi.GPIO + simulation
    │   ├── network.py      ← Bande passante + interfaces
    │   ├── storage.py      ← Disque + I/O
    │   └── system.py       ← CPU, RAM, temp, freq, swap, throttling, procs
    ├── static/
    │   ├── css/main.css    ← Design system (#FF1654, glassmorphisme, tokens)
    │   └── js/
    │       ├── app.js      ← WebSocket, horloge topbar, toasts, actions
    │       ├── dashboard.js← GridStack + persistance layout
    │       ├── bluetooth.js← Modale Bluetooth complète
    │       └── widgets/
    │           ├── gpio.js
    │           ├── system.js
    │           ├── network.js
    │           ├── storage.js
    │           ├── battery.js
    │           └── info.js
    └── templates/
        ├── login.html
        └── index.html
```

---

## 🔌 WebSocket — Événements

| Événement | Sens | Déclencheur | Contenu |
|---|---|---|---|
| `system_snapshot` | Serveur → Client | Connexion | État complet initial |
| `metrics` | Serveur → Client | Toutes les 2s | CPU, RAM, temp, réseau, disque, batterie |
| `gpio_state` | Serveur → Client | Après toggle | `{ pin, state }` broadcast |
| `bt_device_found` | Serveur → Client | Scan actif | Appareil détecté |
| `bt_connection_change` | Serveur → Client | Événement BT | `{ address, connected }` |
| `gpio_toggle` | Client → Serveur | Clic pin | `{ pin, state }` |

---

## 🔐 Configuration

Fichier `/etc/neoberry/neoberry.env`, créé à l'installation et jamais écrasé par une mise à jour :

```env
NEOBERRY_SECRET=xxxxx              # clé de session, générée aléatoirement
NEOBERRY_ENV=production            # désactive le fallback dev
NEOBERRY_BIND=0.0.0.0:5000         # adresse et port d'écoute
NEOBERRY_PAM_SERVICE=neoberry      # service PAM utilisé
NEOBERRY_GROUP=neoberry-users      # groupe autorisé à se connecter
NEOBERRY_DATA=/var/lib/neoberry    # réglages enregistrés depuis l'interface
NEOBERRY_CERT=…  NEOBERRY_KEY=…    # ajoutés par « neoberry https »
```

Après modification : `neoberry restart`.

---

## 🐛 Dépannage

**« Identifiants invalides » alors que le mot de passe est bon**
```bash
# Le compte doit être dans le groupe neoberry-users
neoberry adduser votre_compte
```

**Bluetooth : « bloqué par rfkill » ou « adaptateur éteint »**
Utilisez le bouton Débloquer / Allumer de la fenêtre Bluetooth. Si la puce refuse de s'allumer :
```bash
dmesg | grep -i bluetooth   # erreurs firmware / UART
vcgencmd get_throttled      # 0x0 attendu ; sinon alimentation trop faible
```

**Logs d'erreur `AssertionError: write() before start_response`**
```bash
# Eventlet installé par erreur — le désinstaller
source venv/bin/activate
pip uninstall eventlet -y
neoberry restart
```

**Badge WebSocket rouge / "Déconnecté"**
```bash
neoberry logs
# Chercher la cause dans les logs, souvent lié à eventlet (voir ci-dessus)
```

**Bluetooth inaccessible**
```bash
sudo systemctl status bluetooth
sudo usermod -aG bluetooth $USER
# Reconnexion de session nécessaire
```

**GPIO : permission refusée**
```bash
sudo usermod -aG gpio $USER
# Redémarrage nécessaire
```

**PAM refuse la connexion**
```bash
# Vérifier que l'utilisateur existe bien sur le système Linux
id $USER
# En mode dev (sans PAM) : utiliser admin / neoberry
```

**Température affiche `0°C` ou `—`**
```bash
# Normal sur VM — vcgencmd n'existe que sur RPi
# Sur le Pi, vérifier :
vcgencmd measure_temp
```

---

## 📄 Licence

**CC BY-NC 4.0** — Creative Commons Attribution-NonCommercial 4.0 International

Vous êtes libre de partager et d'adapter ce projet **à condition de** :
- citer l'auteur original (D-Goth / Black-Lab)
- ne pas en faire un usage commercial

[Voir le fichier LICENSE](LICENSE) · [Texte complet de la licence](https://creativecommons.org/licenses/by-nc/4.0/)

---

## 🔗 Liens

- [GitHub — NeoBerry](https://github.com/D-Goth/NeoBerry)
- [Black-Lab.fr](https://www.black-lab.fr)
