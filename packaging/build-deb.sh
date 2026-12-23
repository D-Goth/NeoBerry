#!/bin/sh
# [PKG-09]
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VERSION=$(cat "$ROOT/VERSION")
OUT=${1:-$ROOT/dist}
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
PKG="$STAGE/neoberry"

install -d "$PKG/DEBIAN" "$PKG/usr/lib/neoberry" "$PKG/usr/bin" \
           "$PKG/lib/systemd/system" "$PKG/etc/sudoers.d" "$PKG/etc/pam.d" \
           "$PKG/usr/share/doc/neoberry"

cp -r "$ROOT/app" "$PKG/usr/lib/neoberry/app"
find "$PKG/usr/lib/neoberry/app" -name __pycache__ -prune -exec rm -rf {} +
find "$PKG/usr/lib/neoberry/app" \( -name '.env' -o -name '*.pyc' -o -name '*.log' \) -delete
cp "$ROOT/VERSION" "$PKG/usr/lib/neoberry/VERSION"

install -m 0755 "$ROOT/packaging/files/neoberry"         "$PKG/usr/bin/neoberry"
install -m 0644 "$ROOT/packaging/files/gunicorn.conf.py" "$PKG/usr/lib/neoberry/gunicorn.conf.py"
install -m 0755 "$ROOT/packaging/files/neoberry-doctor" "$PKG/usr/lib/neoberry/neoberry-doctor"
install -m 0644 "$ROOT/packaging/files/neoberry.service" "$PKG/lib/systemd/system/neoberry.service"
install -m 0440 "$ROOT/packaging/files/sudoers"          "$PKG/etc/sudoers.d/neoberry-service"
install -m 0644 "$ROOT/packaging/files/pam"              "$PKG/etc/pam.d/neoberry"
install -m 0644 "$ROOT/LICENSE"                          "$PKG/usr/share/doc/neoberry/copyright"
gzip -9n -c "$ROOT/packaging/changelog" > "$PKG/usr/share/doc/neoberry/changelog.gz"

sed "s/@VERSION@/$VERSION/" "$ROOT/packaging/DEBIAN/control.in" > "$PKG/DEBIAN/control"
size=$(du -sk --exclude=DEBIAN "$PKG" | cut -f1)
echo "Installed-Size: $size" >> "$PKG/DEBIAN/control"
for f in conffiles templates; do install -m 0644 "$ROOT/packaging/DEBIAN/$f" "$PKG/DEBIAN/$f"; done
for f in config postinst prerm postrm; do install -m 0755 "$ROOT/packaging/DEBIAN/$f" "$PKG/DEBIAN/$f"; done

find "$PKG" -type d -exec chmod 0755 {} +
find "$PKG/usr/lib/neoberry" -type f -exec chmod 0644 {} +
chmod 0755 "$PKG/usr/lib/neoberry/neoberry-doctor"

mkdir -p "$OUT"
dpkg-deb --root-owner-group -Zxz --build "$PKG" "$OUT/neoberry_${VERSION}_all.deb" >/dev/null
echo "$OUT/neoberry_${VERSION}_all.deb"
