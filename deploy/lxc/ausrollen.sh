#!/bin/sh
# Spielt den aktuellen Stand (git HEAD + frisch gebaute Oberfläche) in den LXC ein und startet neu.
#   deploy/lxc/ausrollen.sh root@192.168.18.171
# Der vorige Stand bleibt als /opt/bibelschule/code.vorher liegen (Rückweg: zurück umbenennen, neu starten).
set -eu
ZIEL="${1:?Ziel angeben, z. B. root@192.168.18.171}"
cd "$(dirname "$0")/../.."
STAND=$(git rev-parse --short HEAD)
git diff --quiet HEAD || echo "Achtung: nicht committete Änderungen werden NICHT ausgerollt (nur $STAND)."

BAU=$(mktemp -d)
trap 'rm -rf "$BAU"' EXIT
git archive HEAD | tar -x -C "$BAU"
(cd "$BAU/kern/frontend" && npm ci --silent && npm run build --silent \
  && find dist -type f \( -name '*.js' -o -name '*.css' -o -name '*.html' -o -name '*.svg' -o -name '*.json' \) \
       -exec gzip -9 -k {} \;)
rm -rf "$BAU/kern/frontend/node_modules"
echo "$STAND" > "$BAU/STAND"

COPYFILE_DISABLE=1 tar --no-xattrs -C "$BAU" -czf - . | ssh "$ZIEL" '
  set -e
  rm -rf /opt/bibelschule/code.neu && mkdir -p /opt/bibelschule/code.neu
  tar -xzf - -C /opt/bibelschule/code.neu --no-same-owner
  chown -R root:root /opt/bibelschule/code.neu && chmod -R u=rwX,go=rX /opt/bibelschule/code.neu
  /opt/bibelschule/venv/bin/pip install --quiet --disable-pip-version-check -r /opt/bibelschule/code.neu/server/requirements.txt
  /opt/bibelschule/venv/bin/python -m compileall -q /opt/bibelschule/code.neu >/dev/null
  rm -rf /opt/bibelschule/code.vorher
  [ -d /opt/bibelschule/code ] && mv /opt/bibelschule/code /opt/bibelschule/code.vorher
  mv /opt/bibelschule/code.neu /opt/bibelschule/code
  systemctl restart bibelschule
  for i in $(seq 1 20); do
    curl -fs http://127.0.0.1:8170/api/health >/dev/null && break; sleep 1
  done
  curl -fs http://127.0.0.1:8170/api/health && echo " ← läuft, Stand $(cat /opt/bibelschule/code/STAND)"
'
