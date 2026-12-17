#!/bin/sh
# Legt ein Konto an (nur für eingeladene Personen, keine Selbstregistrierung über die Oberfläche):
#   ./neues-konto.sh "Johannes Löwen" "passwort123"
# Alle Konten sehen dieselben Fächer (gemeinsames Lernen) – das Konto regelt nur den Zugang.
set -e
cd "$(dirname "$0")"
if [ -z "$1" ] || [ -z "$2" ]; then
  echo "Nutzung: ./neues-konto.sh \"Benutzername\" \"Passwort (mind. 8 Zeichen)\""
  exit 1
fi
# Im Container (Entwicklung) oder direkt im LXC (Betrieb, deploy/lxc/): dasselbe Skript des Kerns.
if [ -f /etc/bibelschule/umgebung ]; then
  . /etc/bibelschule/umgebung
  cd /opt/bibelschule/kern/backend
  DATA_FILE="$DATEN/kern/subjects.json" /opt/bibelschule/venv/bin/python -m kern_app.create_account "$1" "$2"
else
  docker compose exec -w /app/kern/backend bibelschule env DATA_FILE=/app/data/kern/subjects.json \
    python -m kern_app.create_account "$1" "$2"
fi
