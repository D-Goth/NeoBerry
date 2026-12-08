# NeoBerry — consignes pour Claude

Procédure générale : skill `procedure-black-lab`. Ce fichier ajoute les conventions propres à NeoBerry et prime en cas de conflit.

## Projet
- Tableau de bord web pour Raspberry Pi : GPIO, surveillance système, alimentation, Bluetooth.
- Python 3.11+ / Flask / Flask-SocketIO (mode `threading`, jamais eventlet), Gunicorn worker `gthread`.
- Frontend vanilla JS, un seul CSS (`app/static/css/main.css`), GridStack et Chart.js via CDN.
- Licence CC BY-NC 4.0.

## Conventions
- Pas de commentaires explicatifs dans le nouveau code : codes `[MOD-NN]` documentés dans `docs/REFERENCES.md`.
- Préfixes utilisés : `BTH` (Bluetooth serveur), `BTJ` (Bluetooth interface), `AUT` (authentification), `SYS` (actions système et WebSocket, app.py), `APP` (app.js), `PKG` (empaquetage Debian).
- Textes affichés aux utilisateurs : vouvoiement.
- Chaque module matériel garde un mode simulation pour tourner hors Raspberry Pi.

## Sécurité
- Toute route `/api/*` et tout événement WebSocket exigent une session (`login_required` / `current_user.is_authenticated`).
- Adresses MAC et paramètres validés à l'entrée des routes.
- Les actions root passent uniquement par des commandes listées dans le fichier sudoers.

## Git
- Une branche par fonctionnalité, PR vers `main`, fusion par Loïc.
- Messages de commit en français à l'impératif. Jamais de lien de conversation Claude.
