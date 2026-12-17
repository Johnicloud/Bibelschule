# Bibelschule in einem LXC (ohne Docker)

Die ganze App läuft als **ein** Python-Prozess (`server/`, systemd-Dienst `bibelschule`): Kern, alle Dienste und die
Oberfläche. Früher waren es 18 Docker-Container in einer VM mit rund 1,3 GB RAM. Jetzt sind es im Leerlauf etwa
60 MB, nach Benutzung aller Bereiche unter 100 MB (gemessen 2026-12-17 mit den echten Daten).

## Warum so wenig
- ein Python statt 17: FastAPI, Pydantic, uvicorn werden einmal geladen statt 17-mal
- kein Docker (dockerd, containerd, 18 Hilfsprozesse) und kein eigener Kernel (LXC statt VM)
- Dienste werden erst beim ersten Aufruf geladen (`server/server_app/laden.py`), die Startseite fragt nur Dienste mit
  Kennzahlen ab
- pymupdf und pypdf (zusammen etwa 40 MB) werden erst geladen, wenn wirklich eine PDF verarbeitet wird
- Bibeltext und Kommentare liegen in SQLite (`verse.db`, `eintraege.db`) statt komplett im Speicher. Vorher kostete
  jede Kommentar-Abfrage etwa 140 MB, weil die 32 MB große JSON-Datei ganz eingelesen wurde.

Die Texterkennung (ocrmypdf/Tesseract) läuft als eigener Prozess und braucht kurzzeitig mehr Speicher
(Stücke zu 20 Seiten, 3 Seiten gleichzeitig). Deshalb hat der LXC ein Limit von 2 GB. Belegt wird nur, was gebraucht wird.

## Einrichten (einmal)
1. LXC aus der Vorlage 900 klonen (Debian 13), 2 Kerne, 2048 MB RAM, 512 MB Swap, 40 GB Platte, `onboot=1`.
   Firewall wie bei VM 171: 22 und 8170 nur aus `192.168.18.0/24`.
2. `deploy/lxc/` in den LXC kopieren und `sh einrichten.sh` als root ausführen (Pakete, Benutzer `bibelschule`,
   Ordner, venv, systemd-Dienst).
3. Vom Mac: `deploy/lxc/ausrollen.sh root@<ip>` (Code und gebaute Oberfläche, `pip install`, Neustart).
4. `/etc/bibelschule/umgebung` prüfen (Vorlage `umgebung.beispiel`), Secrets nach `/etc/bibelschule/secrets/`
   (`oidc_client_secret`, `dienst_zugaenge`; Rechte 640, `root:bibelschule`).
5. Daten nach `/srv/bibelschule/data` kopieren (Besitzer `bibelschule`). Beim ersten Start werden `bibel/verse.db`
   und `kommentare/eintraege.db` einmal aus den JSON-Dateien gebaut. `eintraege.json` heißt danach
   `eintraege.json.vor-sqlite`.
6. `systemctl start bibelschule`, `journalctl -u bibelschule -f`. Beim ersten Start bekommt jeder Dienst einmal alle
   Fächer, und die erste Bibel- bzw. Kommentar-Abfrage baut die Datenbanken. Danach **einmal neu starten**
   (`systemctl restart bibelschule`): Die Übernahme der 32 MB Kommentare kostet einmalig etwa 150 MB, die der
   Prozess sonst bis zum nächsten Neustart behält.

## Update
`deploy/lxc/ausrollen.sh root@<ip>` rollt den committeten Stand (`git HEAD`) aus. Der vorige Stand bleibt als
`/opt/bibelschule/code.vorher` liegen. Rückweg: `mv code code.kaputt && mv code.vorher code && systemctl restart bibelschule`.

## Wichtig
- Der interne Port 8171 (alle Dienste ohne Anmeldung) hört nur auf `127.0.0.1`. Nach außen gibt es nur 8170
  (Kern mit Anmeldung, Oberfläche).
- Konto anlegen: `./neues-konto.sh "Name" "Passwort"` im Code-Ordner des LXC (erkennt `/etc/bibelschule/umgebung`).
- Sichern: `/srv/bibelschule/data` (Proxmox-Sicherung des LXC). Die Dienste legen zusätzlich täglich Kopien in
  `backups/` ab.
