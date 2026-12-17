"""Einmalige Einordnung der vorhandenen Lexikon-Einträge (Migration 2026-12-02, Kategorie Person/Ort/Begriff).

Läuft im glossar-Container und ruft den eigenen Dienst über HTTP, damit nur ein Prozess die Datei schreibt:

    sudo cat data/register/registers.json data/register/register.json \
      | sudo docker compose exec -T glossar python -m glossar_app.einordnen_cli [--trocken]

Liest von stdin zwei JSON-Werte hintereinander (Register-Liste mit `art`, Register-Einträge mit `name` und
`register_id`) und gibt die Zahlen je Kategorie und Grund aus."""
import json
import os
import sys
import urllib.request


def lesen(text: str) -> tuple[list, list]:
    dec = json.JSONDecoder()
    registers, pos = dec.raw_decode(text.lstrip())
    rest = text.lstrip()[pos:].lstrip()
    eintraege, _ = dec.raw_decode(rest)
    return registers, eintraege


def nutzlast(registers: list, eintraege: list, trocken: bool) -> dict:
    arten = {r["id"]: r.get("art", "") for r in registers}
    namen = [[e["name"], arten.get(e.get("register_id"), "")] for e in eintraege]
    return {"register_arten": arten, "register_namen": namen, "nur_begriffe": True, "trocken": trocken}


def main() -> None:
    trocken = "--trocken" in sys.argv
    daten = json.dumps(nutzlast(*lesen(sys.stdin.read()), trocken)).encode()
    url = os.getenv("GLOSSAR_URL", "http://localhost:8000")
    req = urllib.request.Request(f"{url}/api/eintraege/einordnen", data=daten, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        print(("Trockenlauf: " if trocken else "Eingeordnet: ") + r.read().decode())


if __name__ == "__main__":
    main()
