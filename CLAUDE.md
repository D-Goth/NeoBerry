# NeoBerry — consignes pour Claude

Procédure générale : skill `procedure-black-lab`. Ce fichier ajoute les conventions propres à NeoBerry et prime en cas de conflit.

## Projet
- Tableau de bord web pour Raspberry Pi : GPIO, surveillance système, alimentation, Bluetooth.
- Python 3.11+ / Flask / Flask-SocketIO (mode `threading`, jamais eventlet), Gunicorn worker `gthread`.
- Frontend vanilla JS, un seul CSS (`app/static/css/main.css`). GridStack, Socket.IO, Chart.js et polices embarqués dans `app/static/vendor` : aucune ressource externe.
- Licence CC BY-NC 4.0.

## Conventions
- Pas de commentaires explicatifs dans le nouveau code : codes `[MOD-NN]` documentés dans `docs/REFERENCES.md`.
- Préfixes utilisés : `BTH`/`BTJ` (Bluetooth serveur/interface), `AUT` (authentification), `SEC` (CSRF, en-têtes, anti-brute-force), `CFG` (réglages), `HWD` (détection du modèle), `GPI`/`GPJ` (GPIO serveur/interface), `NET`/`NTJ` (réseau), `SYS` (app.py et system.py), `APP` (app.js), `DOC` (neoberry-doctor), `PKG` (empaquetage Debian).
- Textes affichés aux utilisateurs : vouvoiement.
- Chaque module matériel garde un mode simulation pour tourner hors Raspberry Pi.
- Cible : tous les Raspberry Pi, du Pi 1 (connecteur 26 broches) au Pi 5. Toute mesure propre à un modèle passe par `core/hardware.py` et se masque quand elle n'existe pas.
- Les modèles mono-cœur (BCM2835) doivent rester fluides : pas de calcul lourd à chaque rafraîchissement.
- Tests : `python3 -m pytest tests`.

## Sécurité
- Toute route `/api/*` et tout événement WebSocket exigent une session (`login_required` / `current_user.is_authenticated`).
- Aucun `onclick`/`onchange` ni `<script>` en ligne : boutons en `data-action`, gérés par `app.js` (CSP `script-src 'self'`).
- Toute requête POST porte le jeton CSRF (en-tête `X-CSRF-Token`, ajouté automatiquement par `fetch` côté client).
- Adresses MAC et paramètres validés à l'entrée des routes.
- Les actions root passent uniquement par des commandes listées dans le fichier sudoers.

## Git
- Une branche par fonctionnalité, PR vers `main`, fusion par le mainteneur.
- Commits et PR : uniquement les fonctions ajoutées ou modifiées, aucun détail personnel.
- Messages de commit en français à l'impératif. Jamais de lien de conversation Claude.
