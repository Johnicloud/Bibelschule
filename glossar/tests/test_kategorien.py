"""Kategorien im Lexikon: feste und eigene, automatische Einordnung, Übernahme aus dem Register, JSON und API."""
import json

import pytest
from fastapi.testclient import TestClient

from glossar_app.adapters.inbound.api import create_app
from glossar_app.adapters.outbound.json_repository import JsonGlossarRepository, JsonKategorienRepository
from glossar_app.application.services import GlossarService
from glossar_app.domain.errors import InvalidInput
from glossar_app.domain.kategorien import einordnen, neuer_schluessel
from glossar_app.domain.models import GlossarEintrag, RegisterVerweis
from glossar_app.einordnen_cli import lesen, nutzlast
from tests.test_service import FakeVerweise, InMemoryRepo

ARTEN = {"rp": "personen", "ro": "orte", "ra": "allgemein"}


@pytest.fixture
def service():
    return GlossarService(InMemoryRepo(), FakeVerweise())


def eintrag(wort, *register_ids):
    return GlossarEintrag(wort, "", "", register_verweise=[RegisterVerweis("f", r, f"e-{wort}") for r in register_ids])


def test_einordnen_herkunft_name_unklar():
    liste = [eintrag("Abraham", "rp"), eintrag("Athen", "ro"), eintrag("Kaesarea"), eintrag("Agape"),
             eintrag("Beides", "rp", "ro"), eintrag("Doppelt"), eintrag("Allgemein", "ra")]
    namen = [("Cäsarea", "orte"), ("Doppelt", "orte"), ("Doppelt", "personen"), ("Agape", "allgemein")]
    e = {x.wort: x.id for x in liste}
    r = einordnen(liste, ARTEN, namen)
    assert r[e["Abraham"]] == ("person", "herkunft")
    assert r[e["Athen"]] == ("ort", "herkunft")
    assert r[e["Kaesarea"]] == ("ort", "name")          # Schreibvariante zählt als gleich
    assert r[e["Agape"]] == ("begriff", "unklar")       # allgemeines Register ordnet nicht ein
    assert r[e["Beides"]] == ("begriff", "unklar")
    assert r[e["Doppelt"]] == ("begriff", "unklar")
    assert r[e["Allgemein"]] == ("begriff", "unklar")


def test_service_einordnen_laesst_eigene_wahl(service):
    a = service.create("Abraham", "", "", [])
    service.register_verweis_hinzufuegen(a.id, "f", "rp", "x")       # ohne art: bleibt Begriff
    b = service.create("Mose", "", "", [], kategorie="ort")           # bewusst falsch gewählt, bleibt
    service.create("Gnade", "", "", [])
    trocken = service.einordnen(ARTEN, [("Mose", "personen")], trocken=True)
    assert trocken == {"person": 1, "ort": 1, "begriff": 1, "grund:herkunft": 1, "grund:unklar": 1}
    assert service.get(a.id).kategorie == "begriff"                   # Trockenlauf ändert nichts
    zahlen = service.einordnen(ARTEN, [("Mose", "personen")])
    assert zahlen["person"] == 1 and service.get(a.id).kategorie == "person"
    assert service.get(b.id).kategorie == "ort"


def test_anlegen_aendern_und_ein_klick(service):
    e = service.create("Areopag", "", "", [])
    assert e.kategorie == "begriff"
    service.update(e.id, "Areopag", "", "Hügel", [])                  # ohne Kategorie: unverändert
    assert service.get(e.id).kategorie == "begriff"
    service.update(e.id, "Areopag", "", "Hügel", [], kategorie="ort")
    assert service.get(e.id).kategorie == "ort"
    assert service.kategorie_setzen(e.id, "person").kategorie == "person"
    with pytest.raises(InvalidInput):
        service.kategorie_setzen(e.id, "gibtsnicht")
    with pytest.raises(InvalidInput):
        service.create("X", "", "", [], kategorie="gibtsnicht")


def test_ins_lexikon_setzt_kategorie_aus_register_art(service):
    neu = service.create("Petrus", "", "", [])
    assert service.register_verweis_hinzufuegen(neu.id, "f", "rp", "p1", art="personen").kategorie == "person"
    # Zusammenführen in einen Eintrag mit eigener Kategorie: die bleibt
    v = service.kategorie_anlegen("Volk")
    juden = service.create("Juden", "", "", [], kategorie=v.schluessel)
    assert service.register_verweis_hinzufuegen(juden.id, "f", "rp", "j1", art="personen").kategorie == "volk"
    # schon verknüpft, aber noch Begriff: Kategorie wird trotzdem gesetzt
    alt = service.create("Athen", "", "", [])
    service.register_verweis_hinzufuegen(alt.id, "f", "ro", "a1")
    assert service.register_verweis_hinzufuegen(alt.id, "f", "ro", "a1", art="orte").kategorie == "ort"


def test_eigene_kategorien(service):
    v = service.kategorie_anlegen("Volk", "Völker")
    assert (v.schluessel, v.mehrzahl, v.eigen) == ("volk", "Völker", True)
    assert service.kategorie_anlegen("völker").schluessel == "volk"     # gibt es schon (auch über Mehrzahl)
    assert service.kategorie_anlegen("Person").schluessel == "person"
    g = service.kategorie_anlegen("Gegenstand")
    assert [k.schluessel for k in service.kategorien()] == ["person", "ort", "begriff", "volk", "gegenstand"]
    e = service.create("Bundeslade", "", "", [], kategorie=g.schluessel)
    assert service.kategorie_loeschen(g.schluessel) == 1
    assert service.get(e.id).kategorie == "begriff"
    with pytest.raises(InvalidInput):
        service.kategorie_loeschen("person")
    with pytest.raises(InvalidInput):
        service.kategorie_anlegen("  ")


def test_neuer_schluessel():
    assert neuer_schluessel("Völker", set()) == "voelker"
    assert neuer_schluessel("Volk", {"volk"}) == "volk-2"
    assert neuer_schluessel("!!", set()) == "kategorie"


def test_json_alte_daten_ohne_kategorie_sind_begriff(tmp_path):
    datei = tmp_path / "eintraege.json"
    datei.write_text(json.dumps([{"id": "1", "wort": "Agape", "stellen": []}]), "utf-8")
    repo = JsonGlossarRepository(datei)
    e = repo.get("1")
    assert e.kategorie == "begriff"
    e.kategorie = "ort"
    repo.save(e)
    assert json.loads(datei.read_text("utf-8"))[0]["kategorie"] == "ort"
    kr = JsonKategorienRepository(tmp_path / "kategorien.json")
    assert kr.list() == []
    s = GlossarService(repo, FakeVerweise(), kr)
    s.kategorie_anlegen("Volk", "Völker")
    assert [(k.schluessel, k.mehrzahl, k.eigen) for k in JsonKategorienRepository(tmp_path / "kategorien.json").list()] \
        == [("volk", "Völker", True)]


def test_api(service):
    c = TestClient(create_app(service))
    e = c.post("/api/eintraege", json={"wort": "Rom", "kategorie": "ort"}).json()
    assert e["kategorie"] == "ort"
    assert c.put(f"/api/eintraege/{e['id']}", json={"wort": "Rom"}).json()["kategorie"] == "ort"
    assert c.put(f"/api/eintraege/{e['id']}/kategorie", json={"kategorie": "begriff"}).json()["kategorie"] == "begriff"
    assert c.put(f"/api/eintraege/{e['id']}/kategorie", json={"kategorie": "nix"}).status_code == 422
    r = c.post(f"/api/eintraege/{e['id']}/register-verweise",
               json={"subject_id": "f", "register_id": "ro", "eintrag_id": "x", "art": "orte"})
    assert r.json()["kategorie"] == "ort"
    k = c.post("/api/kategorien", json={"name": "Volk", "mehrzahl": "Völker"}).json()
    assert k == {"schluessel": "volk", "name": "Volk", "mehrzahl": "Völker", "eigen": True}
    assert [x["schluessel"] for x in c.get("/api/kategorien").json()] == ["person", "ort", "begriff", "volk"]
    assert c.delete("/api/kategorien/volk").json() == {"zurueck_zu_begriff": 0}
    z = c.post("/api/eintraege/einordnen", json={"register_arten": {}, "register_namen": [["Rom", "orte"]]}).json()
    assert z["ort"] == 1


def test_cli_liest_zwei_json_werte():
    regs, eintr = lesen('[{"id": "rp", "art": "personen"}]\n[{"name": "Petrus", "register_id": "rp"}]')
    n = nutzlast(regs, eintr, True)
    assert n["register_arten"] == {"rp": "personen"} and n["register_namen"] == [["Petrus", "personen"]]
    assert n["trocken"] is True
