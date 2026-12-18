#!/bin/sh
# Legt einen neuen Dienst aus der Vorlage an und trägt ihn in den gemeinsamen Prozess ein (server/server_app/dienste.py).
#   ./neuer-dienst.sh vokabeln "Vokabeln"
# Danach: docker compose up --build -d   (der Dienst erscheint über sein Manifest in der Oberfläche)
set -e
cd "$(dirname "$0")"
name="$1"
label="${2:-$1}"

case "$name" in
  ""|[!a-z]*|*[!a-z0-9-]*) echo "Name: Kleinbuchstaben, Ziffern und Bindestrich, beginnt mit einem Buchstaben (z. B. vokabeln)."; exit 1;;
esac
case "$name" in
  subjects|services|sync|overview|registry|health|docs|redoc|kern|frontend) echo "Der Name \"$name\" ist vergeben."; exit 1;;
esac
case "$label" in
  *"|"*|*"&"*|*"\\"*) echo "Der Anzeigename darf | & \\ nicht enthalten."; exit 1;;
esac
[ -e "$name" ] && { echo "Den Ordner \"$name\" gibt es schon."; exit 1; }

# Jeder Dienst hat ein eigenes Python-Paket (<name>_app), weil alle Dienste in einem Prozess laufen (server.py).
paket="$(printf '%s' "$name" | tr '-' '_')_app"
cp -R dienst-vorlage "$name"
mv "$name/vorlage_app" "$name/$paket"
find "$name" -name __pycache__ -type d -prune -exec rm -rf {} +
find "$name" -type f \( -name '*.py' -o -name '*.html' -o -name '*.txt' -o -name Dockerfile \) \
  -exec sed -i.bak "s|__NAME__|$name|g; s|__LABEL__|$label|g; s|vorlage_app|$paket|g" {} +
find "$name" -name '*.bak' -type f -delete

# Im gemeinsamen Prozess eintragen (server/server_app/dienste.py), direkt vor der Marke am Ende der Liste.
# Daten: data/<name>/items.json (wie in der Vorlage).
sed -i.bak "s|^    # neuer-dienst.sh fügt hier ein$|    Dienst(\"$name\", \"$name\", datei=\"$name/items.json\"),\n&|" server/server_app/dienste.py
rm -f server/server_app/dienste.py.bak

echo "Dienst \"$label\" liegt in ./$name und ist in server/server_app/dienste.py eingetragen."
echo "Starten: docker compose up --build -d (der Kern zeigt ihn über sein Manifest an)"
