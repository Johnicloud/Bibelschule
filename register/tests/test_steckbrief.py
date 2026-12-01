import json

import pytest
from fastapi.testclient import TestClient

from app.adapters.inbound.api import create_app
from app.adapters.outbound.json_repository import JsonRegisterRepository, JsonSteckbriefRepository
from app.application.services import RegisterService, guess_art
from app.application.steckbrief import SteckbriefService
from app.domain.errors import InvalidInput
from app.domain.models import Register


@pytest.fixture
def repos(tmp_path):
    return JsonRegisterRepository(tmp_path / "register.json"), JsonSteckbriefRepository(tmp_path / "steckbrief.json")


@pytest.fixture
def svc(repos):
    return RegisterService(repos[0])


@pytest.fixture
def sb(repos):
    return SteckbriefService(*repos)


@pytest.fixture
def welt(svc):
    namen = svc.create_register("f1", "Namen")
    orte = svc.create_register("f1", "Orte")
    voelker = svc.create_register("f1", "Völker")
    abraham = svc.add_entry(namen.id, "Abraham", ["1Mo 12,1-3", "Hebr 11,8", "1Mo 22"])
    sara = svc.add_entry(namen.id, "Sara", ["1Mo 17,15"])
    ur = svc.add_entry(orte.id, "Ur", ["1Mo 11,28"], lat=30.96, lon=46.10)
    return {"namen": namen, "orte": orte, "voelker": voelker, "abraham": abraham, "sara": sara, "ur": ur}


def _feld(sb, name):
    return next(f for f, _ in sb.felder("f1") if f.name == name)


# Art und Koordinaten
def test_guess_art():
    assert guess_art("Namen") == "personen"
    assert guess_art("Personen") == "personen"
    assert guess_art("Ort") == "orte"
    assert guess_art("Ortsregister") == "orte"
    assert guess_art("Städte") == "orte"
    assert guess_art("Völker") == "allgemein"


def test_register_art_aus_namen_und_aenderbar(svc, welt):
    assert (welt["namen"].art, welt["orte"].art, welt["voelker"].art) == ("personen", "orte", "allgemein")
    r = svc.rename_register(welt["voelker"].id, "Völker", "orte")
    assert r.art == "orte"
    with pytest.raises(InvalidInput):
        svc.rename_register(r.id, "Völker", "quatsch")


def test_koordinaten_nur_im_ortsregister(svc, welt):
    with pytest.raises(InvalidInput, match="Ortsregister"):
        svc.add_entry(welt["namen"].id, "Lot", ["1Mo 13,1"], lat=1.0, lon=2.0)
    with pytest.raises(InvalidInput, match="Ortsregister"):
        svc.set_location(welt["abraham"].id, 1.0, 2.0)
    svc.set_location(welt["abraham"].id, None, None)     # Löschen geht immer
    assert svc.set_location(welt["ur"].id, 31.0, 46.0).lat == 31.0


def test_migration_setzt_art_und_behaelt_alte_koordinaten(repos, svc):
    repo = repos[0]
    repo.save_register(Register(subject_id="f1", name="Namen", id="r1"))        # alt: ohne Art
    repo.save_register(Register(subject_id="f1", name="Ort", id="r2"))
    data_entries = [{"id": "e1", "subject_id": "f1", "register_id": "r1", "name": "Abraham", "lat": 1.5, "lon": 2.5,
                     "refs": []}]
    repo.path.write_text(json.dumps(data_entries), "utf-8")
    bericht = svc.migrate_art()
    assert bericht == {"art_gesetzt": 2, "koordinaten_ausserhalb_orte": 1}
    assert {r.name: r.art for r in repo.list_registers()} == {"Namen": "personen", "Ort": "orte"}
    assert repo.get("e1").lat == 1.5                                              # nicht verloren
    assert svc.migrate_art()["art_gesetzt"] == 0                                  # mehrfach gefahrlos


# Felder
def test_standardfelder_werden_einmal_angelegt(sb, welt):
    namen = [f.name for f, _ in sb.felder("f1")]
    assert namen[0] == "Bedeutung des Namens" and "Herkunft" in namen and "Notizen" in namen
    assert len(sb.felder("f1")) == 7


def test_werte_setzen_und_pruefen(sb, welt):
    a, sara, ur = welt["abraham"], welt["sara"], welt["ur"]
    werte = {
        _feld(sb, "Bedeutung des Namens").id: " Vater vieler Völker ",
        _feld(sb, "Herkunft").id: [ur.id],
        _feld(sb, "Familie und Beziehungen").id: [{"art": "Ehefrau", "person_id": sara.id},
                                                   {"art": "Vater", "name": "Terach"}, {"art": "", "name": ""}],
        _feld(sb, "Wichtige Ereignisse").id: [{"text": "Berufung", "stellen": "1Mose 12,1-3"}],
    }
    s = sb.set_werte(a.id, werte)
    w = {f.name: v for f, v in s["felder"]}
    assert w["Bedeutung des Namens"] == "Vater vieler Völker"
    assert w["Herkunft"] == [ur.id]
    assert w["Familie und Beziehungen"] == [{"art": "Ehefrau", "person_id": sara.id, "name": ""},
                                            {"art": "Vater", "person_id": "", "name": "Terach"}]
    assert w["Wichtige Ereignisse"] == [{"text": "Berufung", "stellen": "1Mo 12,1-3"}]
    with pytest.raises(InvalidInput, match="Ortsregister"):
        sb.set_werte(a.id, {_feld(sb, "Herkunft").id: [sara.id]})              # Person statt Ort
    with pytest.raises(InvalidInput, match="nur ein"):
        haran = sb.repo.save(type(ur)(subject_id="f1", register_id=ur.register_id, name="Haran")) or \
            next(e for e in sb.repo.list("f1") if e.name == "Haran")
        sb.set_werte(a.id, {_feld(sb, "Herkunft").id: [ur.id, haran.id]})
    s = sb.set_werte(a.id, {_feld(sb, "Bedeutung des Namens").id: ""})          # leeren = Wert weg
    assert dict((f.name, v) for f, v in s["felder"])["Bedeutung des Namens"] is None


def test_eigene_felder_typen(sb, welt):
    a = welt["abraham"]
    alter = sb.create_feld("f1", "Lebensalter", "zahl")
    stamm = sb.create_feld("f1", "Stamm", "auswahl", optionen=["Juda", "Levi", "Juda", " "])
    stelle = sb.create_feld("f1", "Schlüsselvers", "bibelstelle", mehrfach=True)
    tag = sb.create_feld("f1", "Gedenktag", "datum")
    assert stamm.optionen == ["Juda", "Levi"]
    s = sb.set_werte(a.id, {alter.id: "175", stamm.id: "Levi", stelle.id: "Röm 4,3; Gal 3,6", tag.id: "2026-10-09"})
    w = {f.name: v for f, v in s["felder"]}
    assert (w["Lebensalter"], w["Stamm"], w["Schlüsselvers"], w["Gedenktag"]) == (175.0, "Levi", ["Röm 4,3", "Gal 3,6"], "2026-10-09")
    for feld, falsch in ((alter, "alt"), (stamm, "Ruben"), (tag, "irgendwann")):
        with pytest.raises(InvalidInput):
            sb.set_werte(a.id, {feld.id: falsch})
    with pytest.raises(InvalidInput):
        sb.create_feld("f1", "lebensalter", "text")                             # Name doppelt
    with pytest.raises(InvalidInput):
        sb.create_feld("f1", "Farbe", "auswahl")                                # ohne Möglichkeiten
    with pytest.raises(InvalidInput, match="Levi"):
        sb.update_feld(stamm.id, optionen=["Juda"])                             # benutzte Möglichkeit
    with pytest.raises(InvalidInput):
        sb.update_feld(stelle.id, mehrfach=False)                                # hat zwei Stellen


def test_geltung_gruppe_und_person(sb, welt):
    a, sara = welt["abraham"], welt["sara"]
    koenige = sb.create_gruppe("f1", "Könige")
    with pytest.raises(InvalidInput):
        sb.create_gruppe("f1", "könige")
    regierung = sb.create_feld("f1", "Regierungszeit", "text", geltung="gruppe", gruppe_id=koenige.id)
    nur_sara = sb.create_feld("f1", "Lachen", "text", geltung="person", eintrag_id=sara.id)
    namen = lambda e: [f.name for f, _ in sb.steckbrief(e.id)["felder"]]
    assert "Regierungszeit" not in namen(a) and "Lachen" not in namen(a) and "Lachen" in namen(sara)
    with pytest.raises(InvalidInput, match="gilt nicht"):
        sb.set_werte(a.id, {regierung.id: "x"})
    sb.set_gruppen(a.id, [koenige.id])
    assert "Regierungszeit" in namen(a)
    sb.set_werte(a.id, {regierung.id: "40 Jahre"})
    sb.set_gruppen(a.id, [])                                                     # aus der Gruppe: Wert bleibt
    s = sb.steckbrief(a.id)
    assert s["verborgen"] == 1 and s["entry"].steckbrief[regierung.id] == "40 Jahre"
    sb.set_gruppen(a.id, [koenige.id])
    assert dict((f.name, v) for f, v in sb.steckbrief(a.id)["felder"])["Regierungszeit"] == "40 Jahre"
    with pytest.raises(InvalidInput, match="eigene Felder"):
        sb.delete_gruppe(koenige.id)
    sb.update_feld(regierung.id, geltung="alle")
    sb.delete_gruppe(koenige.id)
    assert sb.repo.get(a.id).gruppen == []
    assert [g for g, _ in sb.gruppen("f1")] == []


def test_feld_loeschen_nur_mit_bestaetigung(sb, welt):
    a = welt["abraham"]
    feld = sb.create_feld("f1", "Beiname", "text")
    leer = sb.create_feld("f1", "Leer", "text")
    sb.set_werte(a.id, {feld.id: "Freund Gottes"})
    assert dict((f.name, n) for f, n in sb.felder("f1"))["Beiname"] == 1
    with pytest.raises(InvalidInput, match="bestätigen"):
        sb.delete_feld(feld.id)
    assert sb.repo.get(a.id).steckbrief[feld.id] == "Freund Gottes"
    assert sb.delete_feld(leer.id) == 0
    assert sb.delete_feld(feld.id, bestaetigt=True) == 1
    assert feld.id not in sb.repo.get(a.id).steckbrief


def test_umbenennen_sortieren_ausblenden(sb, welt):
    felder = [f for f, _ in sb.felder("f1")]
    notizen = felder[-1]
    sb.update_feld(notizen.id, name="Eigene Notizen", ausgeblendet=True)
    sb.reihenfolge("f1", [notizen.id])
    neu = [f for f, _ in sb.felder("f1")]
    assert neu[0].name == "Eigene Notizen" and neu[0].ausgeblendet and len(neu) == 7


def test_person_loeschen_nimmt_ihre_eigenen_felder_mit(svc, sb, welt):
    feld = sb.create_feld("f1", "Nur Sara", "text", geltung="person", eintrag_id=welt["sara"].id)
    sb.entry_deleted(svc.delete_entry(welt["sara"].id))
    assert feld.id not in [f.id for f, _ in sb.felder("f1")]


# Lexikon
def test_lexikon_vorschlag_person_und_ort(sb, welt):
    a, sara, ur = welt["abraham"], welt["sara"], welt["ur"]
    sb.set_werte(a.id, {_feld(sb, "Herkunft").id: [ur.id],
                        _feld(sb, "Familie und Beziehungen").id: [{"art": "Ehefrau", "person_id": sara.id}],
                        _feld(sb, "Wichtige Ereignisse").id: [{"text": "Berufung", "stellen": "1Mo 12,1"}]})
    v = sb.lexikon_vorschlag(a.id)
    assert v["wort"] == "Abraham" and v["art"] == "personen"
    assert v["stellen"] == ["1Mo 12,1-3", "Hebr 11,8"] and v["weitere_stellen"] == ["1Mo 22"]
    assert "Herkunft: Ur" in v["erklaerung"] and "Ehefrau: Sara" in v["erklaerung"]
    assert "Wichtige Ereignisse:\n- Berufung (1Mo 12,1)" in v["erklaerung"]
    assert v["erklaerung"].endswith("Weitere Stellen: 1Mo 22")
    o = sb.lexikon_vorschlag(ur.id)
    assert o["erklaerung"] == "Koordinaten: 30.96, 46.1" and o["stellen"] == ["1Mo 11,28"]   # ohne Ortsbeschreibung


def test_lexikon_nur_personen_und_orte(svc, sb, welt):
    e = svc.add_entry(welt["voelker"].id, "Hethiter", ["1Mo 15,20"])
    with pytest.raises(InvalidInput):
        sb.lexikon_vorschlag(e.id)


# API
def test_api_ablauf(repos, svc, sb, welt):
    c = TestClient(create_app(svc, sb))
    regs = c.get("/api/registers", params={"subject_id": "f1"}).json()
    assert {r["name"]: r["art"] for r in regs}["Orte"] == "orte"
    felder = c.get("/api/steckbrief/felder", params={"subject_id": "f1"}).json()
    assert len(felder) == 7 and felder[0]["werte_anzahl"] == 0
    g = c.post("/api/steckbrief/gruppen", json={"subject_id": "f1", "name": "Propheten"}).json()
    f = c.post("/api/steckbrief/felder", json={"subject_id": "f1", "name": "Berufung", "typ": "text",
                                                "geltung": "gruppe", "gruppe_id": g["id"]}).json()
    aid = welt["abraham"].id
    s = c.put(f"/api/entries/{aid}/gruppen", json={"gruppen": [g["id"]]}).json()
    assert "Berufung" in [x["name"] for x in s["felder"]]
    s = c.put(f"/api/entries/{aid}/steckbrief", json={"werte": {f["id"]: "Haran"}}).json()
    assert next(x for x in s["felder"] if x["name"] == "Berufung")["wert"] == "Haran"
    assert c.delete(f"/api/steckbrief/felder/{f['id']}").status_code == 422
    assert c.delete(f"/api/steckbrief/felder/{f['id']}", params={"bestaetigt": True}).json() == {"geloeschte_werte": 1}
    assert c.put(f"/api/entries/{aid}/location", json={"lat": 1, "lon": 2}).status_code == 422
    v = c.post("/api/lexikon-vorschlaege", json={"ids": [aid, welt["ur"].id]}).json()
    assert [x["wort"] for x in v] == ["Abraham", "Ur"]
    # Daten liegen in steckbrief.json bzw. am Eintrag in register.json
    assert json.loads(repos[1].path.read_text("utf-8"))["gruppen"][0]["name"] == "Propheten"
    assert json.loads(repos[0].path.read_text("utf-8"))[0]["gruppen"] == [g["id"]]


# Ortsbeschreibung (Bereich orte)
def test_ortsbeschreibung(sb, welt):
    ur, a = welt["ur"], welt["abraham"]
    orte_felder = [f for f, _ in sb.felder("f1", "orte")]
    assert [f.name for f in orte_felder][:2] == ["Beschreibung", "Heutiger Name / Lage"]
    assert len([f for f, _ in sb.felder("f1")]) == 7                       # Personen unberührt
    personen = next(f for f in orte_felder if f.name == "Personen")
    beschreibung = next(f for f in orte_felder if f.name == "Beschreibung")
    s = sb.set_werte(ur.id, {beschreibung.id: "Stadt der Chaldäer", personen.id: [a.id, welt["sara"].id]})
    assert s["bereich"] == "orte"
    with pytest.raises(InvalidInput, match="gilt nicht"):
        sb.set_werte(a.id, {beschreibung.id: "x"})                         # Ortsfeld bei Person
    staedte = sb.create_gruppe("f1", "Städte", "orte")
    sb.create_gruppe("f1", "Städte")                                          # gleicher Name bei Personen erlaubt
    mauer = sb.create_feld("f1", "Stadtmauer", "text", geltung="gruppe", gruppe_id=staedte.id, bereich="orte")
    with pytest.raises(InvalidInput):
        sb.create_feld("f1", "X", "text", geltung="gruppe", gruppe_id=staedte.id)   # Ortsgruppe für Personenfeld
    with pytest.raises(InvalidInput):
        sb.set_gruppen(a.id, [staedte.id])
    sb.set_gruppen(ur.id, [staedte.id])
    sb.set_werte(ur.id, {mauer.id: "ja"})
    v = sb.lexikon_vorschlag(ur.id)
    assert "Beschreibung: Stadt der Chaldäer" in v["erklaerung"] and "Personen: Abraham, Sara" in v["erklaerung"]
    assert "Koordinaten: 30.96, 46.1" in v["erklaerung"]


def test_steckbrief_nicht_fuer_allgemein(svc, sb, welt):
    e = svc.add_entry(welt["voelker"].id, "Hethiter", ["1Mo 15,20"])
    with pytest.raises(InvalidInput):
        sb.steckbrief(e.id)
