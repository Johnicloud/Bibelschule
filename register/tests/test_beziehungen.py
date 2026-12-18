"""Beziehungen zwischen Personen: Gegenrichtung, Ändern/Löschen für beide, Neuanlage, Migration, Export."""
import pytest
from fastapi.testclient import TestClient

from register_app.adapters.inbound.api import create_app
from register_app.adapters.outbound.json_repository import (JsonBeziehungenRepository, JsonRegisterRepository,
                                                   JsonSteckbriefRepository)
from register_app.application.beziehungen import BeziehungenService
from register_app.application.services import RegisterService
from register_app.application.steckbrief import SteckbriefService
from register_app.domain.errors import InvalidInput
from register_app.domain.models import FeldDefinition


@pytest.fixture
def repo(tmp_path):
    return JsonRegisterRepository(tmp_path / "register.json")


@pytest.fixture
def felder(tmp_path):
    return JsonSteckbriefRepository(tmp_path / "steckbrief.json")


@pytest.fixture
def svc(repo):
    return RegisterService(repo)


@pytest.fixture
def bz(repo, tmp_path):
    return BeziehungenService(repo, JsonBeziehungenRepository(tmp_path / "beziehungen.json"))


@pytest.fixture
def welt(svc):
    namen = svc.create_register("f1", "Namen")
    orte = svc.create_register("f1", "Orte")
    p = {n: svc.add_entry(namen.id, n, ["1Mo 12,1"]) for n in ("Abraham", "Sara", "Isaak", "Ismael", "Hagar")}
    p["ur"] = svc.add_entry(orte.id, "Ur", ["1Mo 11,28"])
    p["namen"] = namen
    return p


def art(bz, key):
    return next(a for a in bz.arten("f1") if a.standard == key)


def test_standardarten_einmal(bz):
    keys = [a.standard for a in bz.arten("f1")]
    assert keys == ["ehe", "eltern", "geschwister", "grosseltern", "lehrer", "nachfolge"]
    assert len(bz.arten("f1")) == 6
    assert art(bz, "ehe").gegenseitig and not art(bz, "eltern").gegenseitig


def test_gegenrichtung_ehe_mit_geschlecht(bz, welt):
    a, s = welt["Abraham"], welt["Sara"]
    bz.anlegen(a.id, art(bz, "ehe").id, andere_id=s.id, geschlecht="w", stellen="1Mo 20,12", notiz="Halbschwester")
    bei_a = bz.fuer_person(a.id)["beziehungen"]
    bei_s = bz.fuer_person(s.id)["beziehungen"]
    assert [(x["rolle"], x["andere"]["name"]) for x in bei_a] == [("Ehefrau", "Sara")]
    assert [(x["rolle"], x["andere"]["name"]) for x in bei_s] == [("Ehemann", "Abraham")]   # Abraham als Mann erkannt
    assert bei_s[0]["stellen"] == ["1Mo 20,12"] and bei_s[0]["notiz"] == "Halbschwester"


def test_eltern_kinder_richtung(bz, welt):
    a, i = welt["Abraham"], welt["Isaak"]
    bz.anlegen(a.id, art(bz, "eltern").id, seite="b", andere_id=i.id, geschlecht="m")   # bei Abraham: Sohn Isaak
    assert bz.fuer_person(a.id)["beziehungen"][0]["rolle"] == "Sohn"
    bei_i = bz.fuer_person(i.id)["beziehungen"][0]
    assert bei_i["rolle"] == "Elternteil" and bei_i["seite"] == "a"     # Geschlecht von Abraham noch unbekannt
    bz.set_geschlecht(a.id, "m")
    assert bz.fuer_person(i.id)["beziehungen"][0]["rolle"] == "Vater"


def test_aendern_und_loeschen_gilt_fuer_beide(bz, welt):
    a, h = welt["Abraham"], welt["Hagar"]
    b = bz.anlegen(a.id, art(bz, "ehe").id, andere_id=h.id, geschlecht="w")
    bz.aendern(b.id, h.id, art(bz, "ehe").id, andere_id=a.id, notiz="Nebenfrau", stellen="1Mo 16,3")
    assert bz.fuer_person(a.id)["beziehungen"][0]["notiz"] == "Nebenfrau"
    bz.loeschen(b.id)
    assert bz.fuer_person(a.id)["beziehungen"] == [] and bz.fuer_person(h.id)["beziehungen"] == []


def test_doppelt_und_selbst_abgelehnt(bz, welt):
    a, s = welt["Abraham"], welt["Sara"]
    bz.anlegen(a.id, art(bz, "ehe").id, andere_id=s.id)
    with pytest.raises(InvalidInput):
        bz.anlegen(s.id, art(bz, "ehe").id, andere_id=a.id)    # andere Richtung, gleiche Ehe
    with pytest.raises(InvalidInput):
        bz.anlegen(a.id, art(bz, "ehe").id, andere_id=a.id)
    with pytest.raises(InvalidInput):
        bz.anlegen(a.id, art(bz, "ehe").id, andere_id=welt["ur"].id)  # Ort ist keine Person


def test_neue_person_wird_angelegt(bz, repo, welt):
    a = welt["Abraham"]
    bz.anlegen(a.id, art(bz, "geschwister").id, neue_person="Nahor", geschlecht="m", stellen="1Mo 11,27")
    nahor = next(e for e in repo.list("f1") if e.name == "Nahor")
    assert nahor.register_id == welt["namen"].id and nahor.geschlecht == "m"
    assert [r.format() for r in nahor.refs] == ["1Mo 11,27"]
    assert bz.fuer_person(nahor.id)["beziehungen"][0]["andere"]["name"] == "Abraham"
    # gleicher Name nochmal: keine zweite Person
    bz.anlegen(a.id, art(bz, "lehrer").id, seite="b", neue_person="nahor")
    assert sum(1 for e in repo.list("f1") if e.name.lower() == "nahor") == 1


def test_eigene_art_und_loeschen_mit_bestaetigung(bz, welt):
    onkel = bz.create_art("f1", "Onkel", "Neffe / Nichte")
    with pytest.raises(InvalidInput):
        bz.create_art("f1", "Onkel", "Neffe / Nichte")
    with pytest.raises(InvalidInput):
        bz.create_art("f1", "Onkel")   # Gegenrichtung fehlt
    freund = bz.create_art("f1", "Freund", gegenseitig=True)
    assert freund.rolle_a == freund.rolle_b
    bz.anlegen(welt["Isaak"].id, onkel.id, seite="a", andere_id=welt["Ismael"].id)
    assert bz.fuer_person(welt["Ismael"].id)["beziehungen"][0]["rolle"] == "Neffe / Nichte"
    with pytest.raises(InvalidInput):
        bz.delete_art(onkel.id)
    assert bz.delete_art(onkel.id, bestaetigt=True) == 1
    assert bz.fuer_person(welt["Isaak"].id)["beziehungen"] == []


def test_person_loeschen_nimmt_beziehungen_mit(bz, svc, welt):
    a, s = welt["Abraham"], welt["Sara"]
    bz.anlegen(a.id, art(bz, "ehe").id, andere_id=s.id)
    bz.person_geloescht(svc.delete_entry(s.id))
    assert bz.fuer_person(a.id)["beziehungen"] == []


def test_texte_fuer_export(bz, welt):
    a = welt["Abraham"]
    bz.set_geschlecht(welt["Isaak"].id, "m")
    bz.anlegen(a.id, art(bz, "ehe").id, andere_id=welt["Sara"].id, geschlecht="w")
    bz.anlegen(a.id, art(bz, "eltern").id, seite="b", andere_id=welt["Isaak"].id)
    bz.anlegen(a.id, art(bz, "eltern").id, seite="b", andere_id=welt["Ismael"].id)
    t = bz.texte("f1")
    assert t[a.id] == "Ehefrau: Sara; Kinder: Isaak, Ismael"   # Ismael ohne Geschlecht: gemischt -> Kinder
    bz.set_geschlecht(welt["Ismael"].id, "m")
    bz.anlegen(a.id, art(bz, "ehe").id, andere_id=welt["Hagar"].id, geschlecht="w")
    assert bz.texte("f1")[a.id] == "Ehefrauen: Hagar, Sara; Söhne: Isaak, Ismael"
    assert t[welt["Isaak"].id] == "Vater: Abraham"   # Abraham ist durch die Ehe als Mann bekannt


def test_migration_altes_feld(bz, repo, felder, welt):
    feld = FeldDefinition(subject_id="f1", name="Familie und Beziehungen", typ="beziehungen", standard="familie")
    felder.save_feld(feld)
    a = repo.get(welt["Abraham"].id)
    a.steckbrief = {feld.id: [{"art": "Ehefrau", "person_id": welt["Sara"].id, "name": ""},
                              {"art": "Bruder", "person_id": "", "name": "Haran"},
                              {"art": "Onkel", "person_id": welt["Isaak"].id, "name": ""}], "x": "bleibt"}
    repo.save(a)
    stand = bz.migrate_feld(felder)
    assert stand["felder"] == 1 and stand["beziehungen"] == 3 and stand["neue_personen"] == 1 and stand["neue_arten"] == 1
    assert repo.get(a.id).steckbrief == {"x": "bleibt"}
    assert not [f for f in felder.list_felder() if f.typ == "beziehungen"]
    rollen = {x["andere"]["name"]: x["rolle"] for x in bz.fuer_person(a.id)["beziehungen"]}
    assert rollen == {"Sara": "Ehefrau", "Haran": "Bruder", "Isaak": "Onkel"}
    assert bz.migrate_feld(felder)["beziehungen"] == 0    # zweiter Lauf ändert nichts


def test_lexikon_mit_beziehungen(bz, repo, felder, welt):
    sb = SteckbriefService(repo, felder)
    sb.beziehungen_texte = bz.texte
    bz.anlegen(welt["Abraham"].id, art(bz, "ehe").id, andere_id=welt["Sara"].id, geschlecht="w")
    assert "Beziehungen: Ehefrau: Sara" in sb.lexikon_vorschlag(welt["Abraham"].id)["erklaerung"]


def test_api(repo, felder, svc, bz, welt):
    c = TestClient(create_app(svc, SteckbriefService(repo, felder), bz))
    arten = c.get("/api/beziehungsarten", params={"subject_id": "f1"}).json()
    ehe = next(a for a in arten if a["standard"] == "ehe")
    r = c.post("/api/beziehungen", json={"person_id": welt["Abraham"].id, "art_id": ehe["id"],
                                         "andere_id": welt["Sara"].id, "geschlecht": "w"})
    assert r.status_code == 201 and r.json()["beziehungen"][0]["rolle"] == "Ehefrau"
    bid = r.json()["neu_id"]
    sara = c.get(f"/api/entries/{welt['Sara'].id}/beziehungen").json()
    assert sara["beziehungen"][0]["rolle"] == "Ehemann" and sara["person"]["geschlecht"] == "w"
    eintraege = c.get("/api/entries", params={"register_id": welt["namen"].id}).json()
    assert next(e for e in eintraege if e["name"] == "Sara")["beziehungen_anzahl"] == 1
    csv = c.get("/api/export", params={"register_id": welt["namen"].id, "mit_beziehungen": True}).content.decode("utf-8-sig")
    assert "Beziehungen" in csv.splitlines()[0] and "Ehemann: Abraham" in csv
    assert "Beziehungen" not in c.get("/api/export", params={"register_id": welt["namen"].id}).content.decode("utf-8-sig")
    assert c.post("/api/beziehungen", json={"person_id": welt["Sara"].id, "art_id": ehe["id"],
                                            "andere_id": welt["Abraham"].id}).status_code == 422
    assert c.delete(f"/api/beziehungen/{bid}").status_code == 204
    assert c.get("/api/beziehungen", params={"subject_id": "f1"}).json() == {}
