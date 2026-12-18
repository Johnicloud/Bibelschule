import pytest
from pdfcreator_app.application.ports import DateiSpeicher, PdfRenderer, TextKI, VorlageRepository
from pdfcreator_app.application.services import PdfService
from pdfcreator_app.domain.errors import InvalidInput, NotFound
from pdfcreator_app.domain.standard_vorlage import STANDARD_VORLAGE_ID, standard_vorlage


class InMemoryVorlagen(VorlageRepository):
    def __init__(self): self.d = {}
    def list(self): return list(self.d.values())
    def get(self, i): return self.d.get(i)
    def save(self, v): self.d[v.id] = v
    def delete(self, i): self.d.pop(i, None)


class InMemoryDateien(DateiSpeicher):
    def __init__(self): self.d = {}
    def speichere(self, i, inhalt): self.d[i] = inhalt
    def lies(self, i): return self.d.get(i)
    def loesche(self, i): self.d.pop(i, None)


class FakeRenderer(PdfRenderer):
    """Statt echtem PDF: merkt sich nur, womit es aufgerufen wurde."""
    def __init__(self): self.letzter_aufruf = None
    def fuelle(self, vorlage_pdf, werte, felder, titel=None):
        self.letzter_aufruf = (vorlage_pdf, werte, felder)
        self.letzter_titel = titel
        return b"%PDF-ausgefuellt"
    def text_auslesen(self, pdf):
        return "Fach: ___  Name: ___"


class FakeKI(TextKI):
    def frage(self, prompt): return "- Fach\n- Name\n- Gemeinde"


@pytest.fixture
def vorlagen():
    repo = InMemoryVorlagen()
    repo.save(standard_vorlage())
    return repo


@pytest.fixture
def dateien():
    d = InMemoryDateien()
    d.speichere(STANDARD_VORLAGE_ID, b"%PDF-vorlage")
    return d


@pytest.fixture
def renderer():
    return FakeRenderer()


@pytest.fixture
def svc(vorlagen, dateien, renderer):
    return PdfService(vorlagen, dateien, renderer, ki=FakeKI())


def test_fuellen_merges_buecher_into_werte(svc, renderer):
    pdf = svc.fuellen(STANDARD_VORLAGE_ID, {"fach": "Apostelgeschichte", "name": "Johannes Löwen"},
                       buecher=[{"titel": "Die Apostelgeschichte", "seiten": 200}])
    assert pdf == b"%PDF-ausgefuellt"
    _, werte, felder = renderer.letzter_aufruf
    assert werte["fach"] == "Apostelgeschichte" and werte["buch_0_titel"] == "Die Apostelgeschichte"
    assert werte["buch_0_seiten"] == "200"
    assert any(f.schluessel == "buch_0_titel" for f in felder)


def test_fuellen_rejects_too_many_buecher(svc):
    with pytest.raises(InvalidInput):
        svc.fuellen(STANDARD_VORLAGE_ID, {}, buecher=[{"titel": f"B{i}", "seiten": 1} for i in range(7)])


def test_fuellen_unknown_vorlage_raises_not_found(svc):
    with pytest.raises(NotFound):
        svc.fuellen("gibt-es-nicht", {})


def test_hochladen_speichert_datei_und_ki_vorschlag(svc, dateien):
    vorlage = svc.hochladen("Mein Formular", "formular.pdf", b"%PDF-neu")
    assert vorlage.felder == []   # Positionen trägt man von Hand ein
    assert vorlage.ki_vorschlag == "- Fach\n- Name\n- Gemeinde"
    assert dateien.lies(vorlage.id) == b"%PDF-neu"


def test_hochladen_requires_name(svc):
    with pytest.raises(InvalidInput):
        svc.hochladen(" ", "x.pdf", b"%PDF")


def test_standard_vorlage_kann_nicht_geloescht_werden(svc):
    with pytest.raises(InvalidInput):
        svc.delete(STANDARD_VORLAGE_ID)


def test_delete_entfernt_vorlage_und_datei(svc, dateien):
    vorlage = svc.hochladen("Weg damit", "x.pdf", b"%PDF")
    svc.delete(vorlage.id)
    assert svc.vorlagen.get(vorlage.id) is None
    assert dateien.lies(vorlage.id) is None
    with pytest.raises(NotFound):
        svc.delete(vorlage.id)


def test_summenzeile_bei_mehreren_kapitel_zeilen(svc, renderer):
    svc.fuellen(STANDARD_VORLAGE_ID, {}, buecher=[
        {"titel": "Apostelgeschichte 1–12", "seiten": "12 Kapitel", "kapitel": 12},
        {"titel": "Römerbrief 1–16", "seiten": "16 Kapitel", "kapitel": 16},
        {"titel": "Edition C", "seiten": "219", "kapitel": None}])
    _, werte, _ = renderer.letzter_aufruf
    assert werte["buch_3_titel"] == "Summe Kapitel" and werte["buch_3_seiten"] == "28 Kapitel"


def test_keine_summenzeile_bei_einer_kapitel_zeile_oder_nur_seiten(svc, renderer):
    svc.fuellen(STANDARD_VORLAGE_ID, {}, buecher=[
        {"titel": "Apostelgeschichte 1–12", "seiten": "12 Kapitel", "kapitel": 12},
        {"titel": "Edition C", "seiten": "219"}])
    _, werte, _ = renderer.letzter_aufruf
    assert "buch_2_titel" not in werte


def test_keine_summenzeile_wenn_das_formular_voll_ist(svc, renderer):
    svc.fuellen(STANDARD_VORLAGE_ID, {}, buecher=[
        {"titel": f"Buch {i}", "seiten": f"{i} Kapitel", "kapitel": i} for i in range(1, 7)])
    _, werte, _ = renderer.letzter_aufruf
    assert werte["buch_5_titel"] == "Buch 6" and "buch_6_titel" not in werte


def test_titel_geht_an_den_renderer(svc, renderer):
    svc.fuellen(STANDARD_VORLAGE_ID, {}, titel="  Apostelgeschichte – Lesenachweis (alles) ")
    assert renderer.letzter_titel == "Apostelgeschichte – Lesenachweis (alles)"


def test_dateiname_behaelt_umlaute_und_entfernt_problemzeichen():
    from pdfcreator_app.application.services import dateiname
    assert dateiname("Römerbrief – Lesenachweis Übung 1/2: „Kap.“ *neu*?") == \
        "Römerbrief – Lesenachweis Übung 1 2 „Kap.“ neu.pdf"
    assert dateiname("Apostelgeschichte – Lesenachweis (alles)") == "Apostelgeschichte – Lesenachweis (alles).pdf"
    assert dateiname("") == "ausgefuellt.pdf" and dateiname(None) == "ausgefuellt.pdf"


def test_api_setzt_dateinamen_mit_umlauten(svc):
    from urllib.parse import unquote

    from pdfcreator_app.adapters.inbound.api import create_app
    from fastapi.testclient import TestClient
    antwort = TestClient(create_app(svc)).post(f"/api/vorlagen/{STANDARD_VORLAGE_ID}/fuellen",
                                               json={"werte": {}, "titel": "Römerbrief – Lesenachweis Übung"})
    kopf = antwort.headers["content-disposition"]
    assert unquote(kopf.split("filename*=UTF-8''")[1]) == "Römerbrief – Lesenachweis Übung.pdf"
    assert 'filename="R_merbrief _ Lesenachweis _bung.pdf"' in kopf
