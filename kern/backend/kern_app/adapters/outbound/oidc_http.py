"""Ausgehender Adapter: OIDC-Anbieter über HTTP (Authentik 212), übernommen aus app-kern (adapters/oidc_http.py,
Stand 9567907). Discovery, Code-Tausch mit PKCE, Prüfung des ID-Tokens (Signatur über JWKS, Aussteller, Zielgruppe,
Ablauf), Rückkanal-Token und Lebenszeichen (Refresh-Token-Tausch).
Das Client-Secret kommt nur aus der Umgebung bzw. einer Datei in secrets/, nie aus dem Repo."""
from __future__ import annotations

import threading
import time
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

from kern_app.application.ports import AnbieterNichtErreichbar, OidcAnbieter, OidcErgebnis
from kern_app.domain.errors import AnmeldungAbgelehnt

ALGORITHMEN = ["RS256", "ES256", "PS256"]
CACHE_SEKUNDEN = 3600
LOGOUT_EREIGNIS = "http://schemas.openid.net/event/backchannel-logout"


class HttpOidcAnbieter(OidcAnbieter):
    def __init__(self, aussteller: str, client_id: str, client_secret: str, http: httpx.Client | None = None,
                 scope: str = "openid profile email offline_access") -> None:
        self._aussteller = aussteller.rstrip("/") + "/"
        self.client_id = client_id
        self.client_secret = client_secret
        self.scope = scope
        self.http = http or httpx.Client(timeout=10)
        self._lock = threading.Lock()
        self._discovery: dict[str, Any] | None = None
        self._jwks_cache: dict[str, Any] | None = None
        self._geladen = 0.0

    @property
    def aussteller(self) -> str:
        return self._aussteller

    def _konfig(self) -> dict[str, Any]:
        with self._lock:
            if self._discovery is None or time.time() - self._geladen > CACHE_SEKUNDEN:
                r = self.http.get(self._aussteller + ".well-known/openid-configuration")
                r.raise_for_status()
                self._discovery = dict(r.json())
                self._jwks_cache = None
                self._geladen = time.time()
            return self._discovery

    def _jwks(self, neu: bool) -> dict[str, Any]:
        if self._jwks_cache is None or neu:
            r = self.http.get(self._konfig()["jwks_uri"])
            r.raise_for_status()
            self._jwks_cache = dict(r.json())
        return self._jwks_cache

    @staticmethod
    def _finden(jwks: dict[str, Any], kid: str | None) -> Any:
        return next((jwt.PyJWK(k).key for k in jwks.get("keys", []) if kid in (None, k.get("kid"))), None)

    def _schluessel(self, kid: str | None) -> Any:
        # Unbekannte kid: die Schlüssel wurden gewechselt, darum einmal neu laden.
        schluessel = self._finden(self._jwks(False), kid) or self._finden(self._jwks(True), kid)
        if schluessel is None:
            raise AnmeldungAbgelehnt("Der Schlüssel des Anmeldedienstes ist unbekannt.")
        return schluessel

    def anmelde_url(self, state: str, nonce: str, code_challenge: str, redirect_uri: str,
                    erzwingen: bool = False) -> str:
        parameter = {"response_type": "code", "client_id": self.client_id, "redirect_uri": redirect_uri,
                     "scope": self.scope, "state": state, "nonce": nonce, "code_challenge": code_challenge,
                     "code_challenge_method": "S256"}
        if erzwingen:
            parameter |= {"prompt": "login", "max_age": "0"}
        return str(self._konfig()["authorization_endpoint"]) + "?" + urlencode(parameter)

    def code_einloesen(self, code: str, code_verifier: str, redirect_uri: str) -> OidcErgebnis:
        r = self.http.post(self._konfig()["token_endpoint"], data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
            "code_verifier": code_verifier, "client_id": self.client_id, "client_secret": self.client_secret})
        if r.status_code != 200:
            raise AnmeldungAbgelehnt("Der Anmeldedienst hat die Anmeldung nicht bestätigt.")
        daten = r.json()
        id_token = str(daten.get("id_token") or "")
        claims = self._jwt_pruefen(id_token, ["exp", "iat", "sub", "aud", "iss"])
        return OidcErgebnis(claims=claims, id_token=id_token, refresh_token=str(daten.get("refresh_token") or ""))

    def _jwt_pruefen(self, token: str, pflicht: list[str]) -> dict[str, Any]:
        try:
            kopf = jwt.get_unverified_header(token)
            claims = jwt.decode(token, self._schluessel(kopf.get("kid")), algorithms=ALGORITHMEN,
                                audience=self.client_id, issuer=self._konfig().get("issuer", self._aussteller),
                                options={"require": pflicht}, leeway=30)
        except jwt.PyJWTError as e:
            raise AnmeldungAbgelehnt(f"Das Anmelde-Token ist ungültig ({type(e).__name__}).") from e
        return dict(claims)

    def erneuern(self, refresh_token: str) -> str | None:
        try:
            r = self.http.post(self._konfig()["token_endpoint"], data={
                "grant_type": "refresh_token", "refresh_token": refresh_token,
                "client_id": self.client_id, "client_secret": self.client_secret})
        except httpx.HTTPError as e:
            raise AnbieterNichtErreichbar(str(e)) from e
        if r.status_code == 200:
            return str(r.json().get("refresh_token") or refresh_token)
        if r.status_code in (400, 401):   # invalid_grant: Sitzung bei Authentik beendet oder Token widerrufen
            return None
        raise AnbieterNichtErreichbar(f"HTTP {r.status_code}")

    def abmelde_token_pruefen(self, logout_token: str) -> dict[str, Any]:
        claims = self._jwt_pruefen(logout_token, ["iat", "aud", "iss", "events"])
        if not abmelde_claims_gueltig(claims):
            raise AnmeldungAbgelehnt("Kein gültiges Abmelde-Token.")
        return claims


    def abmelde_url(self, id_token: str, nach: str) -> str | None:
        ende = self._konfig().get("end_session_endpoint")
        if not ende:
            return None
        return str(ende) + "?" + urlencode({"id_token_hint": id_token, "post_logout_redirect_uri": nach,
                                             "client_id": self.client_id})

    def konto_url(self) -> str | None:
        """Authentik: Benutzereinstellungen (Passwort, MFA) liegen unter /if/user/ auf demselben Server."""
        teile = self._aussteller.split("/application/o/")
        return teile[0] + "/if/user/" if len(teile) == 2 else None


def abmelde_claims_gueltig(claims: dict[str, Any]) -> bool:
    """OIDC Back-Channel-Logout 1.0, Abschnitt 2.6: Ereignis vorhanden, keine nonce, sid oder sub gesetzt."""
    events = claims.get("events")
    return (isinstance(events, dict) and LOGOUT_EREIGNIS in events and "nonce" not in claims
            and bool(claims.get("sid") or claims.get("sub")))
