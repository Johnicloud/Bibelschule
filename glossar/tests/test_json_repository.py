import json
import tempfile
from pathlib import Path

from glossar_app.adapters.outbound.json_repository import JsonGlossarRepository
from glossar_app.domain.models import GlossarEintrag, RegisterVerweis, Stellenverweis


def repo():
    return JsonGlossarRepository(Path(tempfile.mkdtemp()) / "eintraege.json")


def test_eintrag_mit_stellen_und_verweis_id_survives_a_save_and_reload():
    r = repo()
    e = GlossarEintrag(wort="λόγος", transliteration="logos", erklaerung="Wort",
                        stellen=[Stellenverweis("Joh.1.1", "v1"), Stellenverweis("Joh.1.14", None)])
    r.save(e)

    geladen = r.get(e.id)
    assert geladen.wort == "λόγος"
    assert [(s.stelle, s.verweis_id) for s in geladen.stellen] == [("Joh.1.1", "v1"), ("Joh.1.14", None)]


def test_delete_entfernt_den_eintrag():
    r = repo()
    e = GlossarEintrag(wort="πνεῦμα", transliteration="pneuma", erklaerung="Geist")
    r.save(e)
    r.delete(e.id)
    assert r.get(e.id) is None
    assert r.list() == []


def test_register_verweise_survives_a_save_and_reload():
    r = repo()
    e = GlossarEintrag(wort="Areopag", transliteration="", erklaerung="Hügel in Athen",
                        register_verweise=[RegisterVerweis("fach-1", "register-orte", "eintrag-42")])
    r.save(e)

    geladen = r.get(e.id)
    assert len(geladen.register_verweise) == 1
    v = geladen.register_verweise[0]
    assert (v.subject_id, v.register_id, v.eintrag_id) == ("fach-1", "register-orte", "eintrag-42")


def test_alter_eintrag_ohne_register_verweise_feld_bleibt_lesbar():
    """Migrationssicherheit: eine Datei von vor dieser Erweiterung hat das Feld noch gar nicht."""
    path = Path(tempfile.mkdtemp()) / "eintraege.json"
    path.write_text(json.dumps([{"id": "abc", "wort": "λόγος", "transliteration": "logos",
                                  "erklaerung": "Wort", "stellen": []}]), "utf-8")
    geladen = JsonGlossarRepository(path).get("abc")
    assert geladen.register_verweise == []
