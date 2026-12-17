import pytest
from bibel_app.application.ports import (DateiSpeicher, IndexRepository, PdfText, Texterkennung, VersRepository,
                                   VerseExtractor, VerweisRepository)
from bibel_app.application.services import BibelService
from bibel_app.domain.bible import BOOKS, find_book
from bibel_app.domain.errors import InvalidInput, NotFound
from bibel_app.domain.models import Bibelindex


class InMemoryIndexRepo(IndexRepository):
    def __init__(self): self.d = None
    def get(self): return self.d
    def save(self, index): self.d = index


class InMemoryVersRepo(VersRepository):
    def __init__(self): self.verse = []
    def ersetze_alle(self, verse): self.verse = verse
    def kapitel(self, buch_index, kapitel):
        return sorted((v for v in self.verse if v.buch_index == buch_index and v.kapitel == kapitel),
                     key=lambda v: v.vers)
    def vers(self, buch_index, kapitel, vers):
        return next((v for v in self.verse if v.buch_index == buch_index and v.kapitel == kapitel
                    and v.vers == vers), None)
    def alle(self): return sorted(self.verse, key=lambda v: (v.buch_index, v.kapitel, v.vers))
    def hat_verse(self): return bool(self.verse)


class InMemoryVerweisRepo(VerweisRepository):
    def __init__(self): self.d = {}
    def speichere(self, verweis): self.d[verweis.id] = verweis
    def zu_stelle(self, stelle): return [v for v in self.d.values() if v.stelle == stelle]
    def loesche(self, verweis_id): self.d.pop(verweis_id, None)


class InMemoryDateien(DateiSpeicher):
    def __init__(self): self.inhalt = None
    def speichere(self, inhalt): self.inhalt = inhalt
    def lies(self): return self.inhalt


class FakeText(PdfText):
    """Tut so, als hätte sie Genesis auf Seite 1 und Johannes auf Seite 500 gefunden."""
    def buchseiten_erkennen(self, pdf):
        return {find_book("1Mo").index: 1, find_book("Joh").index: 500}


class FakeExtractor(VerseExtractor):
    """Liefert für 1. Mose immer zwei feste Verse, egal welche Seiten übergeben werden."""
    def buch_verse(self, pdf, von_seite, bis_seite):
        return [(1, 1, "Im Anfang schuf Gott die Himmel und die Erde."), (1, 2, "Die Erde aber war wüst und leer.")]


class FakeTexterkennung(Texterkennung):
    """Tut so, als bräuchte jeder Inhalt, der noch nicht mit 'ERKANNT:' beginnt, eine Texterkennung."""
    def noetig(self, pdf): return not pdf.startswith(b"ERKANNT:")
    def erkennen(self, pdf): return b"ERKANNT:" + pdf


@pytest.fixture
def svc():
    return BibelService(InMemoryIndexRepo(), InMemoryDateien(), FakeText(), InMemoryVersRepo(), FakeExtractor(),
                        InMemoryVerweisRepo())


@pytest.fixture
def svc_mit_texterkennung():
    return BibelService(InMemoryIndexRepo(), InMemoryDateien(), FakeText(), InMemoryVersRepo(), FakeExtractor(),
                        InMemoryVerweisRepo(), FakeTexterkennung())


def test_hochladen_speichert_datei_und_erkannte_seiten(svc):
    index = svc.hochladen("meine-bibel.pdf", b"%PDF-fake")
    assert index.dateiname == "meine-bibel.pdf"
    assert len(index.buchseiten) == len(BOOKS)
    gen = index.seite_von(find_book("1Mo").index)
    assert gen.seite == 1 and gen.erkannt is True
    jud = index.seite_von(find_book("Jud").index)
    assert jud.seite is None and jud.erkannt is False
    assert svc.datei() == b"%PDF-fake"


def test_hochladen_ueberspringt_die_seiten_erkennung_wenn_texterkennung_noetig_ist(svc_mit_texterkennung):
    """Ein gescanntes Faksimile (siehe fraktur_ocr.py) hat beim Hochladen noch keine Textebene – die Seiten-
    Erkennung kann darauf noch nicht ansetzen, das holt `nach_dem_hochladen_im_hintergrund` nach."""
    index = svc_mit_texterkennung.hochladen("faksimile.pdf", b"gescannt, kein text")
    assert index.dateiname == "faksimile.pdf"
    assert all(b.seite is None for b in index.buchseiten)
    assert svc_mit_texterkennung.datei() == b"gescannt, kein text"


def test_hochladen_mit_bereits_erkanntem_text_erkennt_die_seiten_wie_gewohnt(svc_mit_texterkennung):
    index = svc_mit_texterkennung.hochladen("meine-bibel.pdf", b"ERKANNT:%PDF-fake")
    gen = index.seite_von(find_book("1Mo").index)
    assert gen.seite == 1 and gen.erkannt is True


def test_nach_dem_hochladen_im_hintergrund_erkennt_text_dann_seiten_dann_verse(svc_mit_texterkennung):
    svc_mit_texterkennung.hochladen("faksimile.pdf", b"gescannt, kein text")
    svc_mit_texterkennung.nach_dem_hochladen_im_hintergrund()
    assert svc_mit_texterkennung.datei() == b"ERKANNT:gescannt, kein text"
    gen = svc_mit_texterkennung.index().seite_von(find_book("1Mo").index)
    assert gen.seite == 1 and gen.erkannt is True
    assert svc_mit_texterkennung.hat_verse() is True


def test_nach_dem_hochladen_im_hintergrund_ueberspringt_die_texterkennung_wenn_nicht_noetig(svc_mit_texterkennung):
    svc_mit_texterkennung.hochladen("meine-bibel.pdf", b"ERKANNT:%PDF-fake")
    svc_mit_texterkennung.nach_dem_hochladen_im_hintergrund()
    assert svc_mit_texterkennung.datei() == b"ERKANNT:%PDF-fake"   # unverändert, keine doppelte Erkennung
    assert svc_mit_texterkennung.hat_verse() is True


def test_hochladen_rejects_empty_file(svc):
    with pytest.raises(InvalidInput):
        svc.hochladen("leer.pdf", b"")


def test_seite_setzen_overrides_and_clears_erkannt_flag(svc):
    svc.hochladen("b.pdf", b"x")
    index = svc.seite_setzen(find_book("1Mo").index, 7)
    gen = index.seite_von(find_book("1Mo").index)
    assert gen.seite == 7 and gen.erkannt is False   # von Hand überschrieben, nicht mehr "erkannt"


def test_seite_setzen_validates(svc):
    with pytest.raises(InvalidInput):
        svc.seite_setzen(999, 1)
    with pytest.raises(InvalidInput):
        svc.seite_setzen(find_book("1Mo").index, 0)


def test_stelle_chapter_one_is_exact(svc):
    svc.hochladen("b.pdf", b"x")
    ergebnis = svc.stelle("1. Mose 1,1")
    assert ergebnis == {"buch": "1Mo", "name": "1. Mose", "kapitel": 1, "seite": 1, "genau": True}


def test_stelle_other_chapters_are_interpolated_between_this_and_the_next_known_book(svc):
    svc.hochladen("b.pdf", b"x")
    # 1Mo hat 50 Kapitel, Seite 1 bis (näheste bekannte Seite danach) 500 = Johannes.
    ergebnis = svc.stelle("1Mo 25")   # Kapitel 25 von 50 -> etwa die Mitte
    assert ergebnis["genau"] is False
    assert 1 < ergebnis["seite"] < 500


def test_stelle_raises_when_book_has_no_page_yet(svc):
    svc.hochladen("b.pdf", b"x")
    with pytest.raises(NotFound):
        svc.stelle("2Mo 1")   # 2. Mose wurde von FakeText nicht erkannt


def test_index_without_upload_lists_all_books_empty():
    svc = BibelService(InMemoryIndexRepo(), InMemoryDateien(), FakeText())
    index = svc.index()
    assert len(index.buchseiten) == len(BOOKS)
    assert all(b.seite is None for b in index.buchseiten)


def test_hochladen_allein_liest_noch_keine_verse(svc):
    """Verse einlesen ist bewusst ein eigener Schritt (verse_im_hintergrund_einlesen), nicht Teil von
    hochladen() selbst – das dauert bei einer ganzen Bibel 1-2 Minuten, zu lang für eine Antwort."""
    svc.hochladen("b.pdf", b"x")
    assert svc.kapitel("1Mo", 1)["verse"] == []
    assert svc.hat_verse() is False


def test_verse_im_hintergrund_einlesen_extracts_verses_for_recognized_books(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    ergebnis = svc.kapitel("1Mo", 1)
    assert ergebnis["buch"] == "1Mo" and ergebnis["kapitel_gesamt"] == 50
    assert [v["text"] for v in ergebnis["verse"]] == [
        "Im Anfang schuf Gott die Himmel und die Erde.", "Die Erde aber war wüst und leer."]
    assert svc.hat_verse() is True


def test_verse_im_hintergrund_einlesen_without_wiring_does_nothing():
    svc = BibelService(InMemoryIndexRepo(), InMemoryDateien(), FakeText())   # kein verse_repo/extractor
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()   # darf nicht knallen
    assert svc.hat_verse() is False


def test_kapitel_validates_book_and_chapter_number(svc):
    with pytest.raises(InvalidInput):
        svc.kapitel("Xyz", 1)
    with pytest.raises(InvalidInput):
        svc.kapitel("Jud", 2)   # Judas hat nur 1 Kapitel


def test_kapitel_is_empty_before_any_upload():
    svc = BibelService(InMemoryIndexRepo(), InMemoryDateien(), FakeText(), InMemoryVersRepo(), FakeExtractor())
    assert svc.kapitel("1Mo", 1)["verse"] == []


def test_hochladen_without_extractor_wiring_skips_verses_silently():
    svc = BibelService(InMemoryIndexRepo(), InMemoryDateien(), FakeText())   # kein verse_repo/extractor
    index = svc.hochladen("b.pdf", b"x")
    assert index.dateiname == "b.pdf"   # Seiten-Erkennung funktioniert weiterhin ohne Verse


def test_kapitel_output_carries_the_stable_id_per_vers(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    verse = svc.kapitel("1Mo", 1)["verse"]
    assert [v["id"] for v in verse] == ["1Mo.1.1", "1Mo.1.2"]


def test_nachschlagen_returns_the_chapter_text_and_marks_the_requested_verse(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    ergebnis = svc.nachschlagen("1Mo 1,2")
    assert ergebnis["buch"] == "1Mo" and ergebnis["markiert"] == 2
    assert [v["text"] for v in ergebnis["verse"]] == [
        "Im Anfang schuf Gott die Himmel und die Erde.", "Die Erde aber war wüst und leer."]


def test_nachschlagen_without_verse_marks_nothing(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    ergebnis = svc.nachschlagen("1Mo 1")
    assert ergebnis["markiert"] is None


def test_wort_resolves_a_single_word_within_its_verse(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    ergebnis = svc.wort("1Mo.1.1.3")
    assert ergebnis["wort"] == "schuf" and ergebnis["vers_id"] == "1Mo.1.1"
    assert ergebnis["vers_text"].startswith("Im Anfang schuf Gott")


def test_wort_without_word_part_returns_the_whole_verse(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    ergebnis = svc.wort("1Mo.1.1")
    assert ergebnis["wort"] is None and ergebnis["vers_id"] == "1Mo.1.1"


def test_wort_rejects_a_word_index_beyond_the_verse(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    with pytest.raises(InvalidInput):
        svc.wort("1Mo.1.1.999")


def test_wort_raises_when_the_verse_itself_is_not_read_yet(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    with pytest.raises(NotFound):
        svc.wort("1Mo.5.1")   # nur Kapitel 1 hat die FakeExtractor-Verse


def test_verweis_anlegen_und_wieder_finden(svc):
    v = svc.verweis_anlegen("1Mo.1.1", "register-eintrag", "register-service:entry-42", "Schöpfung")
    assert v.stelle == "1Mo.1.1" and v.titel == "Schöpfung"
    gefunden = svc.verweise_zu("1Mo.1.1")
    assert len(gefunden) == 1 and gefunden[0].id == v.id
    assert svc.verweise_zu("1Mo.1.2") == []


def test_verweis_anlegen_validates(svc):
    with pytest.raises(InvalidInput):
        svc.verweis_anlegen("keine gueltige stelle", "notiz", "x", None)
    with pytest.raises(InvalidInput):
        svc.verweis_anlegen("1Mo.1.1", "  ", "x", None)
    with pytest.raises(InvalidInput):
        svc.verweis_anlegen("1Mo.1.1", "notiz", "  ", None)


def test_verweis_loeschen(svc):
    v = svc.verweis_anlegen("1Mo.1.1", "notiz", "x", None)
    svc.verweis_loeschen(v.id)
    assert svc.verweise_zu("1Mo.1.1") == []


def test_verweise_without_wiring_are_harmless():
    svc = BibelService(InMemoryIndexRepo(), InMemoryDateien(), FakeText())   # kein verweis_repo
    assert svc.verweise_zu("1Mo.1.1") == []
    with pytest.raises(InvalidInput):
        svc.verweis_anlegen("1Mo.1.1", "notiz", "x", None)


def test_suche_findet_treffer_ueber_alle_verse_mit_kontextsatz(svc):
    # FakeExtractor liefert für jedes erkannte Buch (hier 1Mo und Joh) dieselben zwei Verse.
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    treffer = svc.suche("wüst")
    assert [t["stelle"] for t in treffer] == ["1Mo.1.2", "Joh.1.2"]
    t = treffer[0]
    assert t["buch"] == "1Mo" and t["name"] == "1. Mose" and t["kapitel"] == 1 and t["vers"] == 2
    assert t["kontext"] == "Die Erde aber war wüst und leer."


def test_suche_ignores_case_and_matches_multiple_verses(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    treffer = svc.suche("ERDE")
    assert [t["stelle"] for t in treffer] == ["1Mo.1.1", "1Mo.1.2", "Joh.1.1", "Joh.1.2"]


def test_suche_rejects_empty_word(svc):
    with pytest.raises(InvalidInput):
        svc.suche("   ")


def test_suche_without_match_returns_empty_list(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    assert svc.suche("Dinosaurier") == []


def test_suche_without_verses_returns_empty_list():
    svc = BibelService(InMemoryIndexRepo(), InMemoryDateien(), FakeText())   # kein verse_repo
    assert svc.suche("Gott") == []


def test_suche_respects_limit(svc):
    svc.hochladen("b.pdf", b"x")
    svc.verse_im_hintergrund_einlesen()
    assert svc.suche("Erde", limit=1) == svc.suche("Erde")[:1]
