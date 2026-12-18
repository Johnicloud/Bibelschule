import pytest
from fastapi.testclient import TestClient

from glossar_app.adapters.inbound.api import create_app
from glossar_app.application.services import GlossarService
from glossar_app.domain.namen import schluessel, vergleiche
from tests.test_service import FakeVerweise, InMemoryRepo


@pytest.mark.parametrize("a,b", [("Ägypten", "Aegypten"), ("Cäsarea", "Kaesarea"), ("Jesaja", "Jesaia"),
                                 ("Hanna", "Hana"), ("Bethlehem", "Bethlehem"), ("Philippus", "Filippus"), ("Mose", "MOSE"),
                                 ("Kapernaum", "Capernaum"), ("Bethlehem", "Betlehem")])
def test_gleich(a, b):
    assert vergleiche(a, b) == ("gleich", 1.0), (schluessel(a), schluessel(b))


@pytest.mark.parametrize("a,b", [("Elia", "Elias"), ("Mose", "Moses"), ("Nebukadnezar", "Nebukadnezzar II"),
                                 ("Abraham", "Abram"), ("Hanna", "Anna")])
def test_aehnlich(a, b):
    assert vergleiche(a, b)[0] == "aehnlich"


@pytest.mark.parametrize("a,b", [("Saul", "Paulus"), ("Ur", "Ai"), ("Juda", "Judas Iskariot"), ("Maria", "Martha")])
def test_verschieden(a, b):
    assert vergleiche(a, b) is None


def test_aehnliche_mit_verknuepfung_zuerst():
    svc = GlossarService(InMemoryRepo(), FakeVerweise())
    elias = svc.create("Elias", "", "Prophet", [])
    anders = svc.create("Prophet Elia", "", "", [])
    svc.register_verweis_hinzufuegen(anders.id, "f1", "r1", "e1")
    svc.create("Paulus", "", "", [])
    treffer = svc.aehnliche("Elia", "f1", "r1", "e1")
    assert [(t[0].wort, t[1]) for t in treffer] == [("Prophet Elia", "verknuepft"), ("Elias", "aehnlich")]
    c = TestClient(create_app(svc))
    out = c.post("/api/eintraege/aehnlich", json={"begriffe": [{"name": "Elia"}, {"name": "Ninive"}]}).json()
    assert [t["eintrag"]["wort"] for t in out[0]] == ["Elias"] and out[1] == []
