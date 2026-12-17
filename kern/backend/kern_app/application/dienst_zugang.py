"""Dienst-Zugang für Maschinen (z. B. MCP-Gateway, Gast 214): festes Bearer-Token, NUR lesen.

Erlaubt ist ausschließlich GET auf die weitergereichten Dienste (/api/<dienst>/…) und auf /api/openapi.json.
Alles andere (eigene Wege des Kerns wie Konten, Fächer, Anmeldung; jede andere Methode) wird mit 403 abgewiesen.
Jeder Zugang ist einem festen Konto zugeordnet (nur zur Zuordnung im Protokoll, gibt keine weiteren Rechte).

Die Tokens selbst stehen nirgends im Kern, nur ihr SHA-256-Wert, in `secrets/dienst_zugaenge` (eine Zeile je Zugang):
    <name> <sha256-hex des Tokens> <Benutzername des Kontos>
Ohne Datei ist der Dienst-Zugang aus. Einrichtung: Proxmox-Repo docs/40-dienste/171-bibelschule.md."""
import hashlib
import hmac
import re
from dataclasses import dataclass

# Erste Pfadteile der eigenen Wege des Kerns: nie über den Dienst-Zugang, auch wenn ein Dienst so hieße.
KERN_WEGE = {"health", "registry", "login", "logout", "anmelden", "me", "accounts", "subjects", "noten", "services",
             "sync", "overview", "docs", "openapi.json"}
OPENAPI_KERN = "/api/openapi.json"
_DIENST_PFAD = re.compile(r"^/api/([a-z0-9][a-z0-9_-]*)/(.+)$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class DienstZugang:
    name: str
    token_sha256: str
    konto: str

    def passt(self, token: str) -> bool:
        return hmac.compare_digest(hashlib.sha256(token.encode("utf-8")).hexdigest(), self.token_sha256)


def zugaenge_lesen(text: str) -> list[DienstZugang]:
    """Factory mit Prüfregeln: ungültige Zeilen brechen den Start ab (lieber kein Zugang als ein falscher)."""
    zugaenge = []
    for nr, zeile in enumerate(text.splitlines(), 1):
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#"):
            continue
        teile = zeile.split(maxsplit=2)
        if len(teile) != 3 or not _HEX64.match(teile[1].lower()):
            raise ValueError(f"dienst_zugaenge Zeile {nr}: erwartet '<name> <sha256-hex> <konto>'")
        zugaenge.append(DienstZugang(teile[0], teile[1].lower(), teile[2].strip()))
    return zugaenge


def finden(zugaenge: list[DienstZugang], token: str) -> DienstZugang | None:
    treffer = None
    for z in zugaenge:   # alle vergleichen, gleich lange Laufzeit
        if z.passt(token):
            treffer = z
    return treffer


def darf_lesen(methode: str, pfad: str, dienste: set[str]) -> bool:
    """Nur GET, nur /api/openapi.json oder /api/<bekannter dienst>/<pfad>, ohne ./.. im Pfad."""
    if methode != "GET":
        return False
    if pfad == OPENAPI_KERN:
        return True
    treffer = _DIENST_PFAD.match(pfad)
    if not treffer or treffer.group(1) in KERN_WEGE or treffer.group(1) not in dienste:
        return False
    return not any(teil in (".", "..") for teil in treffer.group(2).split("/"))
