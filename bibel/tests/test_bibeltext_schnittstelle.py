import pytest
"""Port BibeltextQuelle, Gegenprüfung (Versanzahl-Tabelle, Prüfliste) und die stabile API dazu."""
from fastapi.testclient import TestClient

from bibel_app.adapters.inbound.api import create_app
from bibel_app.adapters.outbound.json_repository import JsonVersRepository
from bibel_app.adapters.outbound.sqlite_vers_repository import SqliteVersRepository
from bibel_app.adapters.outbound.textdatei_quelle import TextdateiBibeltextQuelle
from bibel_app.application.services import BibelService
from bibel_app.domain.bible import Stelle, find_book
from bibel_app.domain.gegenpruefung import gegenpruefen, versanzahl_tabelle
from bibel_app.domain.models import Vers
from tests.test_service import FakeText, InMemoryDateien, InMemoryIndexRepo


def vers(buch, k, n, text):
    b = find_book(buch).index
    return Vers(buch_index=b, kapitel=k, vers=n, text=text, id=Stelle(b, k, n).format())


def test_tabelle_hat_alle_kapitel_in_deutscher_zaehlung():
    tab = versanzahl_tabelle()
    assert len(tab) == 66 and sum(len(k) for k in tab.values()) == 1189
    assert len(tab["Joel"]) == 4 and len(tab["Mal"]) == 3 and len(tab["Ps"]) == 150


def test_gegenpruefung_trennt_vers_eins_an_eindeutiger_satzgrenze():
    tab = {"Jud": [3]}
    verse = [vers("Jud", 1, 2, "kurz"), vers("Jud", 1, 3, "kurz")]   # Kapitel 1 ohne Vers 1, kein Kapitel davor
    _, pruef = gegenpruefen(verse, tab)
    assert [p["art"] for p in pruef] == ["vers1-fehlt"]

    lang = "Das ist der lange letzte Vers von Kapitel eins mit viel Text darin. Dies ist Vers eins des neuen."
    tab = {"Rut": [2, 2, 0, 0]}
    verse = [vers("Rut", 1, 1, "a"), vers("Rut", 1, 2, lang), vers("Rut", 2, 2, "b")]
    neu, pruef = gegenpruefen(verse, tab)
    k2 = [v for v in neu if v.kapitel == 2]
    assert k2[0].vers == 1 and k2[0].text == "Dies ist Vers eins des neuen."
    assert [p["art"] for p in pruef if p["kapitel"] == 2] == ["getrennt"]


def test_gegenpruefung_meldet_fehlende_verse_und_kapitel():
    tab = {"Rut": [3, 2, 1, 1]}
    verse = [vers("Rut", 1, 1, "a"), vers("Rut", 1, 3, "c"), vers("Rut", 2, 1, "a")]
    _, pruef = gegenpruefen(verse, tab)
    arten = {(p["kapitel"], p["art"]) for p in pruef}
    assert (1, "vers-fehlt") in arten and (2, "zu-wenig") in arten
    assert (3, "kapitel-fehlt") in arten and (4, "kapitel-fehlt") in arten


def test_textdatei_ist_austauschbare_quelle(tmp_path):
    datei = tmp_path / "bibel.tsv"
    datei.write_text("# Testbibel\nJoh\t3\t16\tAlso hat Gott die Welt geliebt.\nJoh\t3\t17\tDenn Gott.\nXyz\t1\t1\tkaputt\n",
                     "utf-8")
    quelle = TextdateiBibeltextQuelle(datei, "Testbibel")
    svc = BibelService(InMemoryIndexRepo(), InMemoryDateien(), FakeText(), quelle=quelle)
    k = svc.nachschlagen("Joh 3,16-17")
    assert k["quelle"] == "Testbibel" and [v["vers"] for v in k["verse"]] == [16, 17]
    assert k["bereich"] == {"von": 16, "bis": 17}
    assert svc.suche("welt")[0]["stelle"] == "Joh.3.16"
    assert svc.pruefliste()[0]["art"] == "zeile"


@pytest.mark.parametrize("repo_klasse", [JsonVersRepository, SqliteVersRepository])
def test_api_liefert_bereich_abschnitte_pruefliste_und_suche_ohne_grenze(tmp_path, repo_klasse):
    repo = repo_klasse(tmp_path / "verse.json")
    verse = [vers("Ps", 23, n, f"Vers {n} e") for n in range(1, 7)]
    verse[0].ueberschrift, verse[0].parallelstellen = "Der gute Hirte", ["Joh 10,11"]
    repo.ersetze_alle(verse)
    repo.speichere_pruefliste([{"stelle": "Hos 14,1", "art": "vers1-fehlt"}])
    client = TestClient(create_app(BibelService(InMemoryIndexRepo(), InMemoryDateien(), FakeText(), repo)))

    k = client.get("/api/nachschlagen", params={"text": "Ps 23,1-3"}).json()
    assert k["bereich"] == {"von": 1, "bis": 3} and k["markiert"] == 1
    assert k["verse"][0]["ueberschrift"] == "Der gute Hirte" and k["verse"][0]["parallelstellen"] == ["Joh 10,11"]
    assert "ueberschrift" not in k["verse"][1]
    assert client.get("/api/pruefliste").json()[0]["stelle"] == "Hos 14,1"
    assert len(client.get("/api/suche", params={"wort": "e"}).json()) == 6
    ab = client.get("/api/abdeckung").json()
    assert ab["buecher"] == 1 and ab["verse"] == 6 and ab["kapitel_ohne_vers1"] == 0
    # Kapitel über die bestehende, stabile Adresse (schnelllesen/fragenki nutzen genau diese)
    assert len(client.get("/api/kapitel", params={"buch": "Ps", "nummer": 23}).json()["verse"]) == 6


@pytest.mark.parametrize("repo_klasse", [JsonVersRepository, SqliteVersRepository])
def test_versrepository_laedt_neu_wenn_die_datei_sich_aendert(tmp_path, repo_klasse):
    repo = repo_klasse(tmp_path / "verse.json")
    repo.ersetze_alle([vers("Joh", 1, 1, "alt")])
    assert repo.vers(find_book("Joh").index, 1, 1).text == "alt"
    repo.ersetze_alle([vers("Joh", 1, 1, "neu und länger")])
    assert repo.vers(find_book("Joh").index, 1, 1).text == "neu und länger"


def test_sqlite_baut_datenbank_aus_vorhandener_verse_json(tmp_path):
    """Umzug: Es gibt nur die alte verse.json – die Datenbank entsteht beim ersten Zugriff daraus."""
    alt = JsonVersRepository(tmp_path / "verse.json")
    v = vers("Ps", 23, 1, "Der HERR ist mein Hirte")
    v.ueberschrift, v.parallelstellen = "Der gute Hirte", ["Joh 10,11"]
    alt.ersetze_alle([v, vers("Ps", 23, 2, "Er weidet mich")])
    repo = SqliteVersRepository(tmp_path / "verse.json")
    assert not (tmp_path / "verse.db").exists() and repo.hat_verse()
    k = repo.kapitel(find_book("Ps").index, 23)
    assert [x.vers for x in k] == [1, 2] and k[0].ueberschrift == "Der gute Hirte" and k[0].parallelstellen == ["Joh 10,11"]
    assert (tmp_path / "verse.db").exists()


def test_sqlite_suche_ignoriert_gross_klein_auch_bei_umlauten(tmp_path):
    repo = SqliteVersRepository(tmp_path / "verse.json")
    repo.ersetze_alle([vers("Joh", 1, 1, "Ärger und Übel"), vers("Joh", 1, 2, "nichts davon")])
    assert [x.vers for x in repo.suche_verse("ärger")] == [1]
    assert [x.vers for x in repo.suche_verse("ÜBEL")] == [1]
    assert repo.suche_verse("fehlt") == []


def test_sqlite_behaelt_doppelte_versnummern(tmp_path):
    """Liefert die Erkennung eine Versnummer doppelt, behält verse.json beide – die Datenbank auch."""
    repo = SqliteVersRepository(tmp_path / "verse.json")
    repo.ersetze_alle([vers("Joh", 1, 1, "erste Fassung"), vers("Joh", 1, 1, "zweite Fassung"), vers("Joh", 1, 2, "x")])
    assert [v.text for v in repo.kapitel(find_book("Joh").index, 1)] == ["erste Fassung", "zweite Fassung", "x"]
    assert repo.vers(find_book("Joh").index, 1, 1).text == "erste Fassung"
