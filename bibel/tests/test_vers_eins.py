"""Vers 1 am Kapitelanfang (große Kapitelzahl als Grafik, „Psalm N“), Buchgrenzen am Buchtitel, doppelte
Seiten, geteilte Verszahlen – siehe verse_extractor.py."""
import io

from reportlab.pdfgen import canvas

from bibel_app.adapters.outbound.verse_extractor import PyMuPdfVerseExtractor, _parallelstellen

H = 500
FETT, NORMAL, KURSIV = "Helvetica-Bold", "Helvetica", "Helvetica-Oblique"


def _pdf(seiten):
    """seiten: Liste von Seiten; je Seite Zeilen als ("text", [(stueck, font, size), …]) oder
    ("kapitel", [...]) = Zeile mit großer Kapitelzahl-Grafik links davor, ("titel", "Buchtitel")."""
    puffer = io.BytesIO()
    c = canvas.Canvas(puffer, pagesize=(400, H))
    for zeilen in seiten:
        y = H - 60
        for art, inhalt in zeilen:
            if art == "titel":
                c.setFont(FETT, 14)
                c.drawString(60, y, inhalt)
                y -= 24
                continue
            if art == "kapitel":
                c.rect(38, y - 7, 9, 15, fill=1, stroke=0)
            x = 50
            for text, font, size in inhalt:
                c.setFont(font, size)
                c.drawString(x, y, text)
                x += c.stringWidth(text, font, size) + 2
            y -= 12
        c.showPage()
    c.save()
    return puffer.getvalue()


def v(n):
    return (str(n), FETT, 7.2)


def t(s):
    return (s, NORMAL, 8)


def test_kapitelzahl_grafik_trennt_vers_eins_genau_ohne_ueberschrift():
    pdf = _pdf([[
        ("kapitel", [t("Im Anfang schuf Gott.")]),
        ("text", [v(2), t("Die Erde war wüst.")]),
        ("text", [v(3), t("Ende von Kapitel eins.")]),
        ("kapitel", [t("So wurden vollendet der Himmel.")]),
        ("text", [v(2), t("Und Gott ruhte.")]),
    ]])
    assert PyMuPdfVerseExtractor().buch_verse(pdf, 1, None) == [
        (1, 1, "Im Anfang schuf Gott."), (1, 2, "Die Erde war wüst."), (1, 3, "Ende von Kapitel eins."),
        (2, 1, "So wurden vollendet der Himmel."), (2, 2, "Und Gott ruhte."),
    ]


def test_text_vor_dem_ersten_kapitel_faellt_weg():
    pdf = _pdf([[
        ("text", [t("URZEIT Kapitel 1-11")]),
        ("kapitel", [t("Im Anfang schuf Gott.")]),
        ("text", [v(2), t("Die Erde war wüst.")]),
    ]])
    assert PyMuPdfVerseExtractor().buch_verse(pdf, 1, None)[0] == (1, 1, "Im Anfang schuf Gott.")


def test_psalm_ueberschrift_ist_kapitelanfang_mit_nummer():
    pdf = _pdf([[
        ("text", [("Psalm 1", KURSIV, 8)]),
        ("text", [v(1), t("Wohl dem Mann.")]),
        ("text", [v(2), t("Sondern Lust am Gesetz.")]),
        ("text", [("Psalm 2", KURSIV, 8)]),
        ("text", [v(1), t("Warum toben die Heiden?")]),
    ]])
    assert PyMuPdfVerseExtractor().buch_verse(pdf, 1, None) == [
        (1, 1, "Wohl dem Mann."), (1, 2, "Sondern Lust am Gesetz."), (2, 1, "Warum toben die Heiden?")]


def test_buchtitel_begrenzt_das_buch_in_beide_richtungen():
    pdf = _pdf([
        [("text", [v(9), t("Ende des vorigen Buches.")]), ("titel", "Das Buch Josua"),
         ("kapitel", [t("Nach dem Tod Moses.")]), ("text", [v(2), t("Mose ist gestorben.")])],
        [("titel", "Das Buch der Richter"), ("kapitel", [t("Nach dem Tod Josuas befragten die Kinder Israels")]),
         ("text", [v(2), t("den HERRN und sprachen: Wer soll zuerst hinaufziehen?")])],
    ])
    assert PyMuPdfVerseExtractor().buch_verse(pdf, 1, 2) == [
        (1, 1, "Nach dem Tod Moses."), (1, 2, "Mose ist gestorben.")]


def test_doppelte_seite_wird_uebersprungen():
    seite = [("kapitel", [t("Paulus, Apostel.")]), ("text", [v(2), t("Gnade sei mit euch.")])]
    pdf = _pdf([seite, seite])
    assert PyMuPdfVerseExtractor().buch_verse(pdf, 1, None) == [
        (1, 1, "Paulus, Apostel."), (1, 2, "Gnade sei mit euch.")]


def test_verszahl_in_zwei_teilen_wird_zusammengesetzt():
    puffer = io.BytesIO()
    c = canvas.Canvas(puffer, pagesize=(400, H))
    c.setFont(FETT, 7.2); c.drawString(50, H - 60, "15")
    c.setFont(NORMAL, 8); c.drawString(62, H - 60, "Vers fünfzehn.")
    c.setFont(FETT, 7.2); c.drawString(50, H - 72, "1"); c.drawString(54, H - 72, "6")
    c.setFont(NORMAL, 8); c.drawString(62, H - 72, "Vers sechzehn.")
    c.showPage(); c.save()
    verse = PyMuPdfVerseExtractor().buch_verse(puffer.getvalue(), 1, None)
    assert [(k, n) for k, n, _ in verse] == [(1, 15), (1, 16)]


def test_falsche_kleine_verszahl_ist_keine_kapitelgrenze_wenn_das_buch_kapitelzahlen_hat():
    pdf = _pdf([[
        ("kapitel", [t("Anfang.")]),
        ("text", [v(2), t("Zwei.")]),
        ("text", [v(3), t("Drei, dazu eine Liste mit")]),
        ("text", [v(4), t("vier.")]),
        ("text", [v(3), t("Ochsen.")]),
    ]])
    verse = PyMuPdfVerseExtractor().buch_lesen(pdf, 1, None)
    assert {k for k, _, _ in verse.verse} == {1}
    assert verse.hinweise


def test_ueberschrift_und_parallelstellen_gehoeren_zum_folgenden_vers():
    pdf = _pdf([[
        ("kapitel", [t("Anfang.")]),
        ("text", [("Die Hochzeit zu Kana", KURSIV, 8)]),
        ("text", [t("Joh 4,46; 5,1")]),
        ("text", [v(2), t("Jesus war geladen.")]),
    ]])
    ergebnis = PyMuPdfVerseExtractor().buch_lesen(pdf, 1, None)
    assert ergebnis.abschnitte[(1, 2)] == ("Die Hochzeit zu Kana", ["Joh 4,46", "Joh 5,1"])


def test_parallelstellen_ohne_buch_erben_das_buch_davor():
    assert _parallelstellen("Mt 21,12; 3,4; Joh 2,13-16") == ["Mt 21,12", "Mt 3,4", "Joh 2,13-16"]


def test_leerzeichen_nach_ligatur_faellt_weg():
    from bibel_app.adapters.outbound.verse_extractor import _zeile_aus_spans
    zeile = _zeile_aus_spans([{"text": "Tag der P\ufb01 ngsten", "size": 8, "font": "Utopia-Regular"}], 8)
    assert zeile.text == "Tag der Pfingsten"


def test_teil_ueberschrift_in_kapitaelchen_faellt_aus_dem_verstext():
    klein = 8 * 0.7
    pdf = _pdf([[
        ("kapitel", [t("Anfang.")]),
        ("text", [v(2), t("Ende von Kapitel eins.")]),
        ("text", [("D", NORMAL, 8), ("IE", NORMAL, klein), (" Z", NORMAL, 8), ("EIT", NORMAL, klein)]),
        ("text", [("Kapitel 2 - 5", NORMAL, 7)]),
        ("kapitel", [t("Neues Kapitel.")]),
        ("text", [v(2), t("Weiter.")]),
    ]])
    ergebnis = PyMuPdfVerseExtractor().buch_lesen(pdf, 1, None)
    assert ergebnis.verse[1] == (1, 2, "Ende von Kapitel eins.")
    assert ergebnis.abschnitte[(2, 1)][0].startswith("D")
    assert "Kapitel 2 - 5" in ergebnis.abschnitte[(2, 1)][0]


def test_parallelstellen_mit_4mo_und_5mo():
    from bibel_app.adapters.outbound.verse_extractor import _ist_querverweis_zeile
    assert _ist_querverweis_zeile("5Mo 11,1-28; 30,15-20; 1Chr 28,8")
    assert _parallelstellen("4Mo 33,8-9") == ["4Mo 33,8-9"]


def test_klammerzahl_markiert_vers_eins_vor_der_kapitelzahl():
    """Hos 13/14: „[14,1] Samaria muß es büßen“ steht im Druck vor der großen Kapitelzahl 14."""
    pdf = _pdf([[
        ("kapitel", [t("Anfang.")]),
        ("text", [v(2), t("Ende von dreizehn.")]),
        ("text", [("[2,1]", FETT, 7.2), t("Samaria muss es büßen.")]),
        ("kapitel", [v(2), t("Kehre um, o Israel.")]),
        ("text", [v(3), t("Nehmt Worte mit euch.")]),
    ]])
    ergebnis = PyMuPdfVerseExtractor().buch_lesen(pdf, 1, None)
    assert [(k, n) for k, n, _ in ergebnis.verse] == [(1, 1), (1, 2), (2, 1), (2, 2), (2, 3)]
    assert ergebnis.verse[2][2] == "Samaria muss es büßen."
