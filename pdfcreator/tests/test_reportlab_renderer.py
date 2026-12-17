from pathlib import Path

from pdfcreator_app.adapters.outbound.reportlab_renderer import ReportlabPdfRenderer
from pdfcreator_app.domain.standard_vorlage import standard_vorlage
from pypdf import PdfReader

VORLAGE_PDF = (Path(__file__).resolve().parents[1] / "pdfcreator_app" / "adapters" / "outbound" / "vorlagen"
               / "lesenachweis_pflichtlektuere.pdf")


def test_fuellt_die_echte_vorlage_und_text_erscheint_an_der_richtigen_stelle():
    renderer = ReportlabPdfRenderer()
    vorlage = standard_vorlage()
    werte = {"fach": "Apostelgeschichte", "name": "Johannes Löwen", "gemeinde": "Eben-Ezer",
             "buch_0_titel": "Die Apostelgeschichte", "buch_0_seiten": "200"}

    ergebnis = renderer.fuelle(VORLAGE_PDF.read_bytes(), werte, vorlage.felder)

    reader = PdfReader.__new__(PdfReader)
    import io
    reader = PdfReader(io.BytesIO(ergebnis))
    text = reader.pages[0].extract_text()
    assert "Apostelgeschichte" in text and "Johannes Löwen" in text and "Eben-Ezer" in text
    assert "Die Apostelgeschichte" in text and "200" in text
    # Die ursprüngliche Beschriftung der Vorlage muss erhalten bleiben (Overlay, kein Ersetzen)
    assert "Lesenachweis" in text and "Pflichtlektüre" in text


def test_text_auslesen_findet_die_feldbeschriftungen():
    renderer = ReportlabPdfRenderer()
    text = renderer.text_auslesen(VORLAGE_PDF.read_bytes())
    assert "Fach" in text and "Gemeinde" in text


def test_leere_werte_werden_nicht_geschrieben():
    renderer = ReportlabPdfRenderer()
    vorlage = standard_vorlage()
    ergebnis = renderer.fuelle(VORLAGE_PDF.read_bytes(), {"fach": "Nur das Fach"}, vorlage.felder)
    import io
    text = PdfReader(io.BytesIO(ergebnis)).pages[0].extract_text()
    assert "Nur das Fach" in text


def test_fuelle_laeuft_mit_aktuellem_pypdf_ohne_veraltete_aufrufe():
    """Regression 2026-12-01: pypdf 7 wirft DeprecationError bei merge_page auf Seiten ohne Writer.
    Veraltete Aufrufe werden hier zu Fehlern, damit der nächste Versionssprung im Test auffällt."""
    import io
    import warnings

    import pypdf

    renderer = ReportlabPdfRenderer()
    vorlage = standard_vorlage()
    werte = {"fach": "Römerbrief", "name": "Jürgen Häußler", "gemeinde": "Gemeinde Öhringen"}
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        ergebnis = renderer.fuelle(VORLAGE_PDF.read_bytes(), werte, vorlage.felder)

    reader = PdfReader(io.BytesIO(ergebnis))
    assert len(reader.pages) == len(PdfReader(VORLAGE_PDF).pages)
    text = reader.pages[0].extract_text()
    assert "Römerbrief" in text and "Jürgen Häußler" in text and "Gemeinde Öhringen" in text
    assert "Lesenachweis" in text
    assert int(pypdf.__version__.split(".")[0]) < 8


def _feld(schluessel):
    return next(f for f in standard_vorlage().felder if f.schluessel == schluessel)


def test_kurzer_text_bleibt_einzeilig_in_normaler_groesse():
    from pdfcreator_app.adapters.outbound.reportlab_renderer import einpassen
    assert einpassen("Apostelgeschichte 1–12", _feld("buch_0_titel")) == (10, ["Apostelgeschichte 1–12"])
    assert einpassen("112 Kapitel", _feld("buch_0_seiten")) == (10, ["112 Kapitel"])


def test_langer_text_wird_kleiner_oder_umbrochen_aber_nie_breiter_als_das_feld():
    from pdfcreator_app.adapters.outbound.reportlab_renderer import SCHRIFT, einpassen
    from reportlab.pdfbase.pdfmetrics import stringWidth
    feld = _feld("buch_0_titel")
    lang = ("Die Briefe des Apostels Paulus an die Gemeinde in Thessalonich und Überlegungen zur Endzeit "
            "1–28 (4-mal) und 1–7")
    groesse, zeilen = einpassen(lang, feld)
    assert groesse < feld.groesse and groesse >= 5
    assert " ".join(zeilen) == lang                                   # nichts weggelassen
    assert all(stringWidth(z, SCHRIFT, groesse) <= feld.breite for z in zeilen)
    assert len(zeilen) * groesse * 1.12 <= feld.hoehe

    seiten = _feld("buch_0_seiten")
    groesse, zeilen = einpassen("1234 Kapitel", seiten)
    assert all(stringWidth(z, SCHRIFT, groesse) <= seiten.breite for z in zeilen)


def test_kapitel_und_umlaute_erscheinen_vollstaendig_im_pdf():
    import io
    renderer = ReportlabPdfRenderer()
    werte = {"fach": "Neues Testament", "name": "Jürgen Häußler", "gemeinde": "Öhringen",
             "buch_0_titel": "Buch Apostelgeschichte 1–28 (4-mal)", "buch_0_seiten": "112 Kapitel",
             "buch_1_titel": "Römerbrief 1–12", "buch_1_seiten": "12 Kapitel",
             "buch_2_titel": "Summe Kapitel", "buch_2_seiten": "124 Kapitel"}
    ergebnis = renderer.fuelle(VORLAGE_PDF.read_bytes(), werte, standard_vorlage().felder)
    text = PdfReader(io.BytesIO(ergebnis)).pages[0].extract_text()
    for erwartet in ("Apostelgeschichte 1–28 (4-mal)", "112 Kapitel", "Römerbrief 1–12", "124 Kapitel",
                     "Jürgen Häußler", "Öhringen"):
        assert erwartet in text


def test_titel_wird_dokumenttitel_ohne_angaben_der_vorlage():
    import io
    ergebnis = ReportlabPdfRenderer().fuelle(VORLAGE_PDF.read_bytes(), {"fach": "Römerbrief"},
                                             standard_vorlage().felder, titel="Römerbrief – Lesenachweis (alles)")
    meta = PdfReader(io.BytesIO(ergebnis)).metadata
    assert meta.title == "Römerbrief – Lesenachweis (alles)"
    assert meta.author is None
