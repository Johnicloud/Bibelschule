"""Anwendungsfälle: Anmelden über Authentik (OIDC, Authorization Code + PKCE), erneute Bestätigung für heikle
Aktionen, Rückkanal (Back-Channel-Logout) und tägliches Lebenszeichen. Kennt nur Domäne und Ports.

Zuordnung der Konten: Ein Bibelschul-Konto trägt `oidc_sub` (Subject „hashed user ID“ aus Authentik). Beim ersten
Anmelden ohne passendes Konto wird über den Benutzernamen verknüpft, sonst ein neues Konto angelegt. Alle Daten
hängen an den Fächern, nicht am Konto, es geht also nichts verloren. Admin-Recht folgt der Gruppe in Authentik."""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from kern_app.application.ports import AccountRepository, OidcAnbieter, OidcErgebnis, SessionStore, Sitzung
from kern_app.domain import oidc
from kern_app.domain.errors import AnmeldungAbgelehnt, BestaetigungNoetig
from kern_app.domain.models import Account

RUECKRUF = "/api/anmelden/rueckruf"


@dataclass
class Vorgang:
    nonce: str
    code_verifier: str
    ziel: str
    basis: str
    erstellt: float
    bestaetigen: bool = False
    bisher: str = ""


class AnmeldeService:
    def __init__(self, anbieter: OidcAnbieter | None, accounts: AccountRepository, sessions: SessionStore,
                 adressen: list[str], admin_gruppe: str = "bibelschule-admin",
                 benutzer_gruppe: str = "bibelschule-benutzer", uhr: Callable[[], float] = time.time):
        self.anbieter = anbieter
        self.accounts = accounts
        self.sessions = sessions
        self.adressen = [a.rstrip("/") for a in adressen if a.strip()]
        self.admin_gruppe, self.benutzer_gruppe = admin_gruppe, benutzer_gruppe
        self.uhr = uhr
        self._vorgaenge: dict[str, Vorgang] = {}
        self._lock = threading.Lock()

    @property
    def eingerichtet(self) -> bool:
        return self.anbieter is not None and bool(self.adressen)

    def _anbieter(self) -> OidcAnbieter:
        if self.anbieter is None:
            raise AnmeldungAbgelehnt("Die Anmeldung über Authentik ist nicht eingerichtet.")
        return self.anbieter

    def basis_fuer(self, host: str | None) -> str:
        """Adresse der App, unter der der Browser gerade kommt (außen über Pangolin oder innen), sonst die erste."""
        host = (host or "").lower()
        ohne_port = host.split(":")[0]
        return next((a for a in self.adressen if a.split("://", 1)[-1].lower() == host), None) \
            or next((a for a in self.adressen if a.split("://", 1)[-1].lower().split(":")[0] == ohne_port), None) \
            or self.adressen[0]

    # --- Anmelden und erneut bestätigen ----------------------------------------------------------------------
    def beginnen(self, basis: str, ziel: str | None, bestaetigen: bool = False, bisher: str | None = None) -> str:
        anbieter = self._anbieter()
        state, nonce = oidc.zufallswert(), oidc.zufallswert()
        verifier, challenge = oidc.pkce_paar()
        jetzt = self.uhr()
        with self._lock:
            self._vorgaenge = {s: v for s, v in self._vorgaenge.items() if jetzt - v.erstellt <= oidc.VORGANG_GUELTIG}
            self._vorgaenge[state] = Vorgang(nonce, verifier, oidc.sicheres_ziel(ziel), basis, jetzt, bestaetigen,
                                             (bisher or "") if bestaetigen else "")
        return anbieter.anmelde_url(state, nonce, challenge, basis + RUECKRUF, erzwingen=bestaetigen)

    def rueckruf(self, state: str, code: str) -> tuple[str, str]:
        """Prüft den Rückruf und legt die Sitzung an (bzw. frischt sie bei einer Bestätigung auf). (Token, Ziel)."""
        anbieter = self._anbieter()
        with self._lock:
            vorgang = self._vorgaenge.pop(state or "", None)
        if vorgang is None or self.uhr() - vorgang.erstellt > oidc.VORGANG_GUELTIG:
            raise AnmeldungAbgelehnt("Die Anmeldung ist abgelaufen. Bitte noch einmal anmelden.")
        ergebnis = anbieter.code_einloesen(code, vorgang.code_verifier, vorgang.basis + RUECKRUF)
        claims = ergebnis.claims
        if claims.get("nonce") != vorgang.nonce:
            raise AnmeldungAbgelehnt("Die Antwort des Anmeldedienstes passt nicht zu dieser Anmeldung.")
        if not oidc.mfa_erfuellt(claims):
            raise AnmeldungAbgelehnt("Die Anmeldung braucht einen zweiten Faktor (Passkey oder Code).")
        rolle = oidc.rolle(claims, self.admin_gruppe, self.benutzer_gruppe)
        if rolle is None:
            raise AnmeldungAbgelehnt("Dein Konto hat keinen Zugang zur Bibelschule. Bitte beim Admin melden.")
        if vorgang.bestaetigen and not oidc.frisch_genug(claims, vorgang.erstellt):
            raise AnmeldungAbgelehnt("Die Bestätigung hat nicht geklappt. Bitte noch einmal versuchen.")
        konto = self._konto(claims, rolle)
        bisher = self.sessions.get(vorgang.bisher) if vorgang.bisher else None
        if bisher is not None and bisher.account_id == konto.id:
            token = vorgang.bisher
        else:
            token = self.sessions.create(konto.id)
        self._stand(token, ergebnis)
        return token, vorgang.ziel

    def _stand(self, token: str, ergebnis: OidcErgebnis) -> None:
        self.sessions.set_oidc(token, sid=str(ergebnis.claims.get("sid") or "") or None,
                               refresh_token=ergebnis.refresh_token, lebenszeichen=self.uhr(),
                               bestaetigt=oidc.anmeldezeit(ergebnis.claims) or self.uhr())

    def _konto(self, claims: dict, rolle: str) -> Account:
        sub = str(claims["sub"])
        name = str(claims.get("preferred_username") or claims.get("email") or sub)
        konten = self.accounts.list()
        konto = next((a for a in konten if a.oidc_sub == sub), None) \
            or next((a for a in konten if not a.oidc_sub and a.username.lower() == name.lower()), None)
        if konto is None:
            konto = Account(username=name, password_hash="", oidc_sub=sub)
        konto.oidc_sub = sub
        konto.is_admin = rolle == "admin"
        konto.muss_passwort_aendern = False
        konto.vorname = konto.vorname or (str(claims.get("given_name") or "") or None)
        konto.nachname = konto.nachname or (str(claims.get("family_name") or "") or None)
        self.accounts.save(konto)
        return konto

    def bestaetigung_pruefen(self, sitzung: Sitzung | None) -> None:
        """Heikle Aktion: letzte echte Anmeldung höchstens 5 Minuten her, sonst BestaetigungNoetig.
        Ohne Authentik (Notzugang mit Passwort + Code je Anmeldung) gilt jede Sitzung als frisch."""
        if not self.eingerichtet or sitzung is None:
            return
        if self.uhr() - (sitzung.bestaetigt or 0) > oidc.BESTAETIGUNG_GUELTIG:
            raise BestaetigungNoetig("Bitte bestätige diese Aktion noch einmal mit Passkey oder Code.")

    def ist_frisch(self, sitzung: Sitzung | None) -> bool:
        try:
            self.bestaetigung_pruefen(sitzung)
            return True
        except BestaetigungNoetig:
            return False

    # --- Rückkanal und Lebenszeichen -------------------------------------------------------------------------
    def rueckkanal(self, logout_token: str) -> int:
        """Back-Channel-Logout: Authentik meldet eine beendete Sitzung (Gerät abgemeldet, abgelaufen, gesperrt)."""
        claims = self._anbieter().abmelde_token_pruefen(logout_token)
        sid, sub = str(claims.get("sid") or ""), str(claims.get("sub") or "")
        if sid:
            return self.sessions.delete_for_sid(sid)
        konto = next((a for a in self.accounts.list() if a.oidc_sub == sub), None)
        if konto:
            self.sessions.delete_for_account(konto.id)
            return 1
        return 0

    def lebenszeichen(self, token: str, sitzung: Sitzung) -> bool:
        """Einmal am Tag Refresh-Token tauschen: hält die Authentik-Sitzung am Leben, solange die App benutzt wird,
        und merkt, wenn sie dort beendet wurde. False = Sitzung ist beendet. Authentik nicht erreichbar: bleibt."""
        if self.anbieter is None or not sitzung.refresh_token \
                or self.uhr() - sitzung.lebenszeichen < oidc.LEBENSZEICHEN_ALLE:
            return True
        try:
            neu = self.anbieter.erneuern(sitzung.refresh_token)
        except Exception:   # AnbieterNichtErreichbar, Netz, Discovery: kein Grund, jemanden abzumelden
            return True
        if neu is None:
            self.sessions.delete(token)
            return False
        self.sessions.set_oidc(token, refresh_token=neu, lebenszeichen=self.uhr())
        return True

    def konto_url(self) -> str | None:
        return self.anbieter.konto_url() if self.anbieter else None
