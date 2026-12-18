from karteikarten_app.domain.kartentext import zerlege_kartentext


def test_punkte_und_text():
    b = zerlege_kartentext("Kopf\n- a\n• b\n* c\n. d\nEnde")
    assert [x.art for x in b] == ["text", "punkte", "text"]
    assert b[1].zeilen == ["a", "b", "c", "d"]


def test_ohne_leerzeichen_kein_punkt():
    assert zerlege_kartentext("-kein Punkt")[0].art == "text"


def test_nummern_ab_zwei_zeilen():
    assert zerlege_kartentext("1. Mose 3")[0].art == "text"
    b = zerlege_kartentext("3. drei\n4) vier")
    assert b[0].art == "nummern" and b[0].start == 3 and b[0].zeilen == ["drei", "vier"]
