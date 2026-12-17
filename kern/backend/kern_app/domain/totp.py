"""Zwei-Faktor-Anmeldung mit Einmal-Codes aus einer Authenticator-App (TOTP nach RFC 6238: 6 Ziffern, 30 Sekunden,
SHA-1 – das verstehen alle Apps, auch der iPhone-Passwortmanager). Reine Rechnung aus der Standardbibliothek; die
Uhrzeit kommt als Zahl von außen (die Domäne liest keine Uhr)."""
import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote

SCHRITT = 30        # Sekunden je Code
STELLEN = 6
TOLERANZ = 1        # ein Schritt vor/zurück erlaubt (Uhr des Handys geht etwas falsch)
ANZAHL_NOTFALLCODES = 8


def neues_geheimnis() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _code(geheimnis: str, schritt: int) -> str:
    schluessel = base64.b32decode(geheimnis + "=" * (-len(geheimnis) % 8), casefold=True)
    digest = hmac.new(schluessel, struct.pack(">Q", schritt), hashlib.sha1).digest()
    versatz = digest[-1] & 0x0F
    zahl = struct.unpack(">I", digest[versatz:versatz + 4])[0] & 0x7FFFFFFF
    return str(zahl % 10 ** STELLEN).zfill(STELLEN)


def code_zu(geheimnis: str, zeit: float) -> str:
    return _code(geheimnis, int(zeit // SCHRITT))


def pruefen(geheimnis: str, code: str, zeit: float, letzter_schritt: int | None = None) -> int | None:
    """Liefert den Zeitschritt des passenden Codes oder None. Ein schon benutzter Schritt (`letzter_schritt`) zählt
    nicht noch einmal – so kann ein mitgelesener Code nicht ein zweites Mal verwendet werden."""
    code = "".join(c for c in (code or "") if c.isdigit())
    if len(code) != STELLEN:
        return None
    jetzt = int(zeit // SCHRITT)
    for schritt in range(jetzt - TOLERANZ, jetzt + TOLERANZ + 1):
        if letzter_schritt is not None and schritt <= letzter_schritt:
            continue
        if hmac.compare_digest(_code(geheimnis, schritt), code):
            return schritt
    return None


def einrichtungs_adresse(geheimnis: str, konto: str, aussteller: str = "Bibelschule") -> str:
    """otpauth-Adresse für den QR-Code (oder zum Antippen auf dem Handy)."""
    return (f"otpauth://totp/{quote(aussteller)}:{quote(konto)}?secret={geheimnis}&issuer={quote(aussteller)}"
            f"&algorithm=SHA1&digits={STELLEN}&period={SCHRITT}")


def notfallcodes() -> list[str]:
    """Einmal-Codes für den Fall, dass das Handy weg ist; gespeichert wird nur ihr Hash (notfall_hash)."""
    return [f"{secrets.randbelow(10 ** 4):04d}-{secrets.randbelow(10 ** 4):04d}" for _ in range(ANZAHL_NOTFALLCODES)]


def notfall_hash(code: str) -> str:
    return hashlib.sha256("".join(c for c in code if c.isdigit()).encode()).hexdigest()
