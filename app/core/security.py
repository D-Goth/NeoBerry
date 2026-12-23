import hmac
import secrets
import threading
import time

from flask import abort, request, session

CSRF_HEADER = "X-CSRF-Token"
CSRF_FIELD = "csrf_token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# [SEC-01]
def csrf_token() -> str:
    token = session.get(CSRF_FIELD)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_FIELD] = token
    return token


def check_csrf():
    if request.method in SAFE_METHODS or request.path.startswith("/socket.io"):
        return
    expected = session.get(CSRF_FIELD)
    sent = request.headers.get(CSRF_HEADER) or request.form.get(CSRF_FIELD, "")
    if not expected or not hmac.compare_digest(expected, sent):
        abort(400, description="Jeton CSRF manquant ou invalide")


# [SEC-02]
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
       "base-uri 'self'; form-action 'self'; frame-ancestors 'none'")


def security_headers(response):
    response.headers.setdefault("Content-Security-Policy", CSP)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


# [SEC-03]
class LoginThrottle:
    MAX_FAILURES = 5
    WINDOW = 300
    LOCK = 300

    def __init__(self):
        self._lock = threading.Lock()
        self._fails: dict[str, list[float]] = {}
        self._locked: dict[str, float] = {}

    def _keys(self, ip: str, user: str):
        return (f"ip:{ip}",)

    def blocked(self, ip: str, user: str) -> int:
        now = time.time()
        with self._lock:
            wait = [int(until - now) for k in self._keys(ip, user)
                    if (until := self._locked.get(k, 0)) > now]
        return max(wait) + 1 if wait else 0

    def failure(self, ip: str, user: str):
        now = time.time()
        with self._lock:
            for key in self._keys(ip, user):
                recent = [t for t in self._fails.get(key, []) if now - t < self.WINDOW]
                recent.append(now)
                self._fails[key] = recent
                if len(recent) >= self.MAX_FAILURES:
                    self._locked[key] = now + self.LOCK
                    self._fails[key] = []

    def success(self, ip: str, user: str):
        with self._lock:
            for key in self._keys(ip, user):
                self._fails.pop(key, None)
                self._locked.pop(key, None)
