#!/bin/sh
# Richtet einen frischen Debian-13-LXC für die Bibelschule ein (als root im LXC, mehrfach ausführbar).
# Danach: Code mit ausrollen.sh (vom Mac) einspielen, /etc/bibelschule/umgebung anpassen, Daten nach
# /srv/bibelschule/data kopieren, systemctl start bibelschule.
set -eu

apt-get update
apt-get install -y --no-install-recommends python3 python3-venv ocrmypdf tesseract-ocr-deu ghostscript pngquant \
    curl ca-certificates

# Genaue Sprachdaten (tessdata_best) statt der schnellen aus dem Paket: deu, dazu Fraktur für alte Bibeldrucke
TESS=$(dirname "$(find /usr/share/tesseract-ocr -name deu.traineddata | head -1)")
for f in deu deu_latf script/Fraktur; do
  ziel="$TESS/$(basename "$f").traineddata"
  if [ ! -f "$ziel.best" ]; then
    curl -fsSL -o "$ziel.neu" "https://github.com/tesseract-ocr/tessdata_best/raw/main/$f.traineddata"
    mv "$ziel.neu" "$ziel" && touch "$ziel.best"
  fi
done

id bibelschule >/dev/null 2>&1 || useradd --system --home /srv/bibelschule --shell /usr/sbin/nologin bibelschule
install -d -o root -g root -m 755 /opt/bibelschule
install -d -o bibelschule -g bibelschule -m 750 /srv/bibelschule /srv/bibelschule/data
install -d -o root -g bibelschule -m 750 /etc/bibelschule /etc/bibelschule/secrets
[ -f /etc/bibelschule/umgebung ] || install -o root -g bibelschule -m 640 "$(dirname "$0")/umgebung.beispiel" /etc/bibelschule/umgebung
[ -d /opt/bibelschule/venv ] || python3 -m venv /opt/bibelschule/venv

install -m 644 "$(dirname "$0")/bibelschule.service" /etc/systemd/system/bibelschule.service
systemctl daemon-reload
systemctl enable bibelschule
echo "Eingerichtet. Weiter mit ausrollen.sh (Code), dann Daten und /etc/bibelschule/umgebung."
