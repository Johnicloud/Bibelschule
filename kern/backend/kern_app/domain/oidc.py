"""Regeln für die Anmeldung über OIDC (Authentik 212). Reine Rechnung auf geprüften Claims, übernommen aus app-kern
(domain/oidc.py, Stand 9567907), damit alle Apps dieselben Regeln haben.

- MFA: `amr` muss einen zweiten Faktor belegen. Passkey mit Benutzer-Verifikation meldet Authentik als ["user"],
  Passwort + TOTP als ["pwd", "mfa"]. Nur ["pwd"] reicht nicht.
- Zugang: Gruppe `bibelschule-admin` (Admin) oder `bibelschule-benutzer`.
- PKCE (S256), state und nonce gegen untergeschobene oder wiederholte Rückrufe."""
from __future__ import annotations

import base64
import hashlib
import secrets
from collections.abc import Mapping
from typing import Any

MFA_AMR = frozenset({"mfa", "otp", "hwk", "swk", "sc", "fido", "webauthn", "totp", "sms", "user"})
VORGANG_GUELTIG = 10 * 60          # Sekunden zwischen Start und Rückruf
BESTAETIGUNG_GUELTIG = 5 * 60      # so lange gilt eine echte Anmeldung für heikle Aktionen
LEBENSZEICHEN_ALLE = 24 * 60 * 60  # einmal am Tag fragt die App Authentik, ob die Sitzung dort noch gilt


def mfa_erfuellt(claims: Mapping[str, Any]) -> bool:
    amr, acr = claims.get("amr"), claims.get("acr")
    if amr is None and acr is None:
        return True   # Anbieter meldet nichts: MFA erzwingt der Anmelde-Flow von Authentik
    return isinstance(amr, list) and bool(MFA_AMR & {str(a).lower() for a in amr} or len(amr) > 1)


def anmeldezeit(claims: Mapping[str, Any]) -> float:
    """auth_time (letzte echte Anmeldung bei Authentik), sonst 0."""
    wert = claims.get("auth_time")
    return float(wert) if isinstance(wert, int | float) and not isinstance(wert, bool) else 0.0


def frisch_genug(claims: Mapping[str, Any], seit: float, spielraum: float = 60) -> bool:
    """Erneute Bestätigung: Die Anmeldung bei Authentik muss NACH dem Start der Bestätigung passiert sein."""
    return anmeldezeit(claims) >= seit - spielraum


def rolle(claims: Mapping[str, Any], admin_gruppe: str, benutzer_gruppe: str) -> str | None:
    gruppen = {str(g) for g in claims.get("groups") or []}
    if admin_gruppe in gruppen:
        return "admin"
    if benutzer_gruppe in gruppen:
        return "benutzer"
    return None


def pkce_paar() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def zufallswert() -> str:
    return secrets.token_urlsafe(24)


def sicheres_ziel(ziel: str | None) -> str:
    """Nur Pfade dieser App als Rücksprung (kein offener Redirect auf fremde Seiten)."""
    if not ziel or not ziel.startswith("/") or ziel.startswith("//") or "\\" in ziel:
        return "/"
    return ziel
