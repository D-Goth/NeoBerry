import os

# [PKG-10]
bind = os.environ.get("NEOBERRY_BIND", "0.0.0.0:5000")
worker_class = "gthread"
workers = 1
threads = int(os.environ.get("NEOBERRY_THREADS", "8"))
timeout = 120
loglevel = "warning"
chdir = "/usr/lib/neoberry/app"

_cert = os.environ.get("NEOBERRY_CERT")
_key = os.environ.get("NEOBERRY_KEY")
if _cert and _key and os.path.exists(_cert) and os.path.exists(_key):
    certfile = _cert
    keyfile = _key
