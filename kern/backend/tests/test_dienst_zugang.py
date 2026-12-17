"""Dienst-Zugang (Bearer-Token für Maschinen, z. B. MCP-Gateway): nur GET auf Dienste und openapi.json."""
import hashlib

import pytest
from fastapi.testclient import TestClient

from kern_app.adapters.inbound.api import create_app
from kern_app.adapters.outbound.sqlite_session_store import SqliteSessionStore
from kern_app.application.auth_service import AuthService
from kern_app.application.dienst_zugang import darf_lesen, finden, zugaenge_lesen
from kern_app.application.services import SubjectService
from tests.test_auth_service import InMemoryAccounts
from tests.test_service import FakeGateway, InMemoryRepo

TOKEN = "geheimes-dienst-token-fuer-tests"
HASH = hashlib.sha256(TOKEN.encode()).hexdigest()
DIENSTE = {"karteikarten", "register"}


# --- Regeln -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("methode,pfad,erwartet", [
    ("GET", "/api/karteikarten/decks", True),
    ("GET", "/api/karteikarten/openapi.json", True),
    ("GET", "/api/openapi.json", True),
    ("POST", "/api/karteikarten/decks", False),
    ("PUT", "/api/karteikarten/decks/1", False),
    ("PATCH", "/api/karteikarten/decks/1", False),
    ("DELETE", "/api/karteikarten/decks/1", False),
    ("HEAD", "/api/karteikarten/decks", False),
    ("GET", "/api/accounts", False),
    ("GET", "/api/me", False),
    ("GET", "/api/subjects", False),
    ("GET", "/api/subjects/1/overview", False),
    ("GET", "/api/unbekannt/x", False),
    ("GET", "/api/karteikarten", False),
    ("GET", "/api/karteikarten/../accounts", False),
    ("GET", "/api/karteikarten/./decks", False),
])
def test_darf_lesen(methode, pfad, erwartet):
    assert darf_lesen(methode, pfad, DIENSTE) is erwartet


def test_kern_wege_auch_wenn_ein_dienst_so_hiesse():
    assert darf_lesen("GET", "/api/accounts/x", DIENSTE | {"accounts"}) is False


def test_zugaenge_lesen_und_finden():
    zugaenge = zugaenge_lesen(f"# Kommentar\n\nmcp {HASH.upper()} Johannes Löwen\n")
    assert len(zugaenge) == 1 and zugaenge[0].konto == "Johannes Löwen" and zugaenge[0].name == "mcp"
    assert finden(zugaenge, TOKEN) is zugaenge[0]
    assert finden(zugaenge, "falsch") is None


@pytest.mark.parametrize("zeile", ["mcp kein-hash konto", f"mcp {HASH}", "nur-ein-wort"])
def test_ungueltige_zeile_bricht_ab(zeile):
    with pytest.raises(ValueError):
        zugaenge_lesen(zeile)


# --- über die HTTP-API -----------------------------------------------------------------------------------------
@pytest.fixture
def auth(tmp_path):
    a = AuthService(InMemoryAccounts(), SqliteSessionStore(tmp_path / "s.db"))
    a.create_account("johannes", "geheim123", is_admin=True)
    return a


def _client(auth, konto="johannes"):
    service = SubjectService(InMemoryRepo(), FakeGateway())
    zugaenge = zugaenge_lesen(f"mcp {HASH} {konto}")
    return TestClient(create_app(service, auth, None, notzugang=True, dienst_zugaenge=zugaenge))


def _mit(token=TOKEN):
    return {"Authorization": f"Bearer {token}"}


def test_token_darf_lesen(auth):
    c = _client(auth)
    assert c.get("/api/karteikarten/decks", headers=_mit()).status_code == 200
    assert c.get("/api/openapi.json", headers=_mit()).status_code == 200


def test_token_darf_nicht_schreiben_und_keine_kern_wege(auth):
    c = _client(auth)
    for methode in ("post", "put", "patch", "delete"):
        assert getattr(c, methode)("/api/karteikarten/decks/1", headers=_mit()).status_code == 403
    assert c.get("/api/accounts", headers=_mit()).status_code == 403
    assert c.get("/api/me", headers=_mit()).status_code == 403
    assert c.post("/api/subjects", json={"name": "x"}, headers=_mit()).status_code == 403


def test_falsches_token_401(auth):
    c = _client(auth)
    assert c.get("/api/karteikarten/decks", headers=_mit("falsch")).status_code == 401
    assert c.get("/api/karteikarten/decks", headers={"Authorization": "Bearer "}).status_code == 401


def test_ohne_token_weiter_sitzung_noetig(auth):
    c = _client(auth)
    assert c.get("/api/karteikarten/decks").status_code == 401
    assert c.get("/api/health").status_code == 200


def test_konto_fehlt_dann_gesperrt(auth):
    c = _client(auth, konto="gibt-es-nicht")
    assert c.get("/api/karteikarten/decks", headers=_mit()).status_code == 401


def test_ohne_zugaenge_ist_bearer_wirkungslos(auth):
    service = SubjectService(InMemoryRepo(), FakeGateway())
    c = TestClient(create_app(service, auth, None, notzugang=True))
    assert c.get("/api/karteikarten/decks", headers=_mit()).status_code == 401


def test_sitzung_funktioniert_weiter(auth):
    c = _client(auth)
    assert c.post("/api/login", json={"username": "johannes", "password": "geheim123"}).status_code == 200
    assert c.get("/api/karteikarten/decks").status_code == 200
    assert c.get("/api/me").status_code == 200
