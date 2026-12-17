"""Anmeldung über Authentik (OIDC) mit einem nachgebauten Anbieter: Zuordnung der Konten, Sitzung, heikle Aktionen,
Rückkanal, Lebenszeichen, Notzugang."""
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from kern_app.adapters.inbound.api import create_app
from kern_app.adapters.outbound.sqlite_session_store import SqliteSessionStore
from kern_app.application.anmelde_service import AnmeldeService
from kern_app.application.auth_service import AuthService
from kern_app.application.ports import OidcAnbieter, OidcErgebnis
from kern_app.application.services import SubjectService
from kern_app.domain.errors import AnmeldungAbgelehnt
from kern_app.domain.models import Account
from tests.test_auth_service import InMemoryAccounts
from tests.test_service import FakeGateway, InMemoryRepo


class Uhr:
    def __init__(self): self.t = 1_800_000_000.0
    def __call__(self): return self.t


class FakeAnbieter(OidcAnbieter):
    def __init__(self, uhr):
        self.uhr = uhr
        self.claims = {"sub": "sub-johannes", "preferred_username": "akadmin", "groups": ["bibelschule-admin"],
                       "amr": ["user"], "sid": "sid-1"}
        self.nonces = {}
        self.refresh_ok = True
        self.letzte_url = ""

    @property
    def aussteller(self): return "https://login.example/application/o/bibelschule/"

    def anmelde_url(self, state, nonce, code_challenge, redirect_uri, erzwingen=False):
        self.nonces[state] = nonce
        self.letzte_url = f"https://login.example/auth?state={state}&redirect_uri={redirect_uri}" + \
            ("&prompt=login" if erzwingen else "")
        return self.letzte_url

    def code_einloesen(self, code, code_verifier, redirect_uri):
        return OidcErgebnis(claims={**self.claims, "nonce": self.nonces[code], "auth_time": int(self.uhr())},
                            id_token="id", refresh_token="rt-1")

    def erneuern(self, refresh_token):
        return "rt-2" if self.refresh_ok else None

    def abmelde_token_pruefen(self, logout_token):
        if logout_token != "gueltig":
            raise AnmeldungAbgelehnt("Kein gültiges Abmelde-Token.")
        return {"sid": "sid-1", "events": {}}

    def konto_url(self): return "https://login.example/if/user/"


@pytest.fixture
def umgebung(tmp_path):
    uhr = Uhr()
    accounts = InMemoryAccounts()
    alt = Account(username="Johannes Löwen", password_hash="x", is_admin=True, oidc_sub="sub-johannes")
    accounts.save(alt)
    auth = AuthService(accounts, SqliteSessionStore(tmp_path / "s.db", uhr=uhr), uhr=uhr)
    anbieter = FakeAnbieter(uhr)
    anmeldung = AnmeldeService(anbieter, accounts, auth.sessions,
                               ["https://bibelschule.example", "http://192.168.18.171:8170"], uhr=uhr)
    subjects = SubjectService(InMemoryRepo(), FakeGateway([]))
    app = create_app(subjects, auth, anmeldung, notzugang=False)
    return TestClient(app, base_url="https://bibelschule.example"), anbieter, uhr, accounts, alt


def anmelden(client, anbieter, pfad="/api/anmelden?ziel=/"):
    r = client.get(pfad, follow_redirects=False)
    assert r.status_code == 303
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    return client.get(f"/api/anmelden/rueckruf?state={state}&code={state}", follow_redirects=False)


def test_anmelden_ordnet_bestehendes_konto_zu(umgebung):
    client, anbieter, _, accounts, alt = umgebung
    assert client.get("/api/me").status_code == 401
    r = anmelden(client, anbieter)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert "Secure" in r.headers["set-cookie"] and "Max-Age=7776000" in r.headers["set-cookie"]
    me = client.get("/api/me").json()
    assert me["username"] == "Johannes Löwen" and me["is_admin"] and me["authentik"]
    assert len(accounts.list()) == 1                                   # kein zweites Konto, Daten bleiben
    assert "redirect_uri=https://bibelschule.example/api/anmelden/rueckruf" in anbieter.letzte_url


def test_innen_eigene_rueckruf_adresse(umgebung):
    client, anbieter, *_ = umgebung
    client.get("/api/anmelden", headers={"host": "192.168.18.171:8170"}, follow_redirects=False)
    assert "redirect_uri=http://192.168.18.171:8170/api/anmelden/rueckruf" in anbieter.letzte_url


def test_ohne_gruppe_kein_zugang(umgebung):
    client, anbieter, *_ = umgebung
    anbieter.claims["groups"] = ["andere"]
    r = anmelden(client, anbieter)
    assert "anmeldefehler" in r.headers["location"] and client.get("/api/me").status_code == 401


def test_nur_passwort_ohne_zweiten_faktor_abgelehnt(umgebung):
    client, anbieter, *_ = umgebung
    anbieter.claims["amr"] = ["pwd"]
    assert "anmeldefehler" in anmelden(client, anbieter).headers["location"]


def test_neues_konto_fuer_unbekannten_benutzer(umgebung):
    client, anbieter, _, accounts, _ = umgebung
    anbieter.claims |= {"sub": "sub-neu", "preferred_username": "anna", "groups": ["bibelschule-benutzer"]}
    anmelden(client, anbieter)
    me = client.get("/api/me").json()
    assert me["username"] == "anna" and not me["is_admin"] and len(accounts.list()) == 2


def test_heikle_aktion_braucht_frische_anmeldung(umgebung):
    client, anbieter, uhr, *_ = umgebung
    anmelden(client, anbieter)
    assert client.delete("/api/subjects/gibt-es-nicht").status_code == 404      # frisch: geht durch
    uhr.t += 6 * 60
    r = client.delete("/api/subjects/gibt-es-nicht")
    assert r.status_code == 403 and r.json()["bestaetigen"] is True
    assert client.get("/api/subjects").status_code == 200                       # Lesen geht weiter
    assert client.post("/api/anmelden/frisch").status_code == 403
    r = anmelden(client, anbieter, "/api/anmelden/bestaetigen?ziel=/%3Fbestaetigt%3D1")
    assert "prompt=login" in anbieter.letzte_url and r.headers["location"] == "/?bestaetigt=1"
    assert client.delete("/api/subjects/gibt-es-nicht").status_code == 404
    assert client.post("/api/anmelden/frisch").status_code == 204


def test_rueckkanal_beendet_sitzung(umgebung):
    client, anbieter, *_ = umgebung
    anmelden(client, anbieter)
    assert client.post("/api/anmelden/rueckkanal", data={"logout_token": "falsch"}).status_code == 400
    r = client.post("/api/anmelden/rueckkanal", data={"logout_token": "gueltig"})
    assert r.status_code == 200 and r.json() == {"beendet": 1}
    assert client.get("/api/me").status_code == 401


def test_lebenszeichen_bemerkt_beendete_authentik_sitzung(umgebung):
    client, anbieter, uhr, *_ = umgebung
    anmelden(client, anbieter)
    uhr.t += 2 * 24 * 3600
    assert client.get("/api/me").status_code == 200       # Refresh klappt: bleibt angemeldet
    uhr.t += 2 * 24 * 3600
    anbieter.refresh_ok = False
    assert client.get("/api/me").status_code == 401


def test_notzugang_aus(umgebung):
    client, *_ = umgebung
    assert client.post("/api/login", json={"username": "x", "password": "y"}).status_code == 403
    assert client.get("/api/anmelden/info").json() == {"authentik": True, "notzugang": False}


def test_registry_ohne_anmeldung_gesperrt(umgebung):
    """Seit dem gemeinsamen Prozess stehen alle Dienste fest in SERVICES: ohne Anmeldung darf niemand einen
    Dienstnamen auf einen fremden Server umleiten."""
    client = umgebung[0]
    r = client.post("/api/registry", json={"name": "skripte", "url": "http://fremd.example"})
    assert r.status_code == 401
