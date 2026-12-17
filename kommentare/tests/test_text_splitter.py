from kommentare_app.domain.text_splitter import spalte


def test_einfache_marken_teilen_den_text_je_vers():
    text = "16. Erster Kommentar\nnoch mehr dazu\n17. Zweiter Kommentar"
    assert spalte(text) == [
        (16, 16, "Erster Kommentar\nnoch mehr dazu"),
        (17, 17, "Zweiter Kommentar"),
    ]


def test_bereichsmarke_mit_bindestrich():
    text = "18-19. Ein Stück über zwei Verse"
    assert spalte(text) == [(18, 19, "Ein Stück über zwei Verse")]


def test_marke_mit_doppelpunkt_oder_klammer():
    text = "5: Text A\n6) Text B"
    assert spalte(text) == [(5, 5, "Text A"), (6, 6, "Text B")]


def test_unplausibler_sprung_zaehlt_nicht_als_marke():
    text = "16. A\n1948. Keine Verszahl, eher ein Jahr\n17. B"
    assert spalte(text) == [
        (16, 16, "A\n1948. Keine Verszahl, eher ein Jahr"),
        (17, 17, "B"),
    ]


def test_ohne_jede_marke_kommt_alles_als_ein_stueck():
    text = "Ein Kommentar ganz ohne Versnummern."
    assert spalte(text) == [(0, 0, "Ein Kommentar ganz ohne Versnummern.")]


def test_leerer_text_ergibt_keine_stuecke():
    assert spalte("   \n  ") == []


def test_leerzeilen_zwischen_stuecken_bleiben_ohne_leeres_stueck():
    text = "1. Erstes\n\n2. Zweites"
    assert spalte(text) == [(1, 1, "Erstes"), (2, 2, "Zweites")]
