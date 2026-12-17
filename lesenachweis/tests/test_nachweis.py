from datetime import date

from lesenachweis_app.domain.models import Buch, ReadingEntry, ReadingTask
from lesenachweis_app.domain.nachweis import kapitel_bereich, nachweis_zeilen

TAG = date(2026, 11, 1)


def _eintrag(menge, durchlauf=1, buch_id=None):
    return ReadingEntry(day=TAG, amount=menge, durchlauf=durchlauf, buch_id=buch_id)


def test_kapitel_bereich():
    assert kapitel_bereich([12], 28) == "1–12"
    assert kapitel_bereich([1], 28) == "1"
    assert kapitel_bereich([28], 28) == "1–28"
    assert kapitel_bereich([28, 28, 28, 28], 28) == "1–28 (4-mal)"
    assert kapitel_bereich([28, 28, 7, 0], 28) == "1–28 (2-mal) und 1–7"
    assert kapitel_bereich([0], 28) == ""
    assert kapitel_bereich([30], 28) == "1–28"      # zu viel eingetragen: Bereich bleibt im Buch


def test_apostelgeschichte_zwoelf_kapitel():
    t = ReadingTask(subject_id="f", title="Apostelgeschichte", unit="Kapitel", total=28,
                    entries=[_eintrag(5), _eintrag(7)])
    assert nachweis_zeilen(t) == [{"titel": "Apostelgeschichte 1–12", "seiten": "12 Kapitel", "kapitel": 12}]


def test_vier_volle_durchgaenge_ergeben_112_kapitel():
    """Echter Fall vom 2026-12-01: 28 Kapitel, vier Durchgänge, alles gelesen."""
    t = ReadingTask(subject_id="f", title="Buch Apostelgeschichte", unit="Kapitel", total=28, passes=4,
                    entries=[_eintrag(28, n) for n in range(1, 5)])
    assert nachweis_zeilen(t) == [{"titel": "Buch Apostelgeschichte 1–28 (4-mal)", "seiten": "112 Kapitel",
                                   "kapitel": 112}]


def test_mehrere_buecher_in_kapiteln_je_zeile():
    roemer, korinther = Buch(title="Römerbrief", total=16), Buch(title="1. Korinther", total=16)
    t = ReadingTask(subject_id="f", title="Briefe", unit="Kapitel", total=32, buecher=[roemer, korinther],
                    entries=[_eintrag(16, buch_id=roemer.id), _eintrag(3, buch_id=korinther.id)])
    assert nachweis_zeilen(t) == [
        {"titel": "Römerbrief 1–16", "seiten": "16 Kapitel", "kapitel": 16},
        {"titel": "1. Korinther 1–3", "seiten": "3 Kapitel", "kapitel": 3}]


def test_ohne_gelesenes_nur_titel_und_null_kapitel():
    t = ReadingTask(subject_id="f", title="Neues Testament", unit="Kapitel", total=260)
    assert nachweis_zeilen(t) == [{"titel": "Neues Testament", "seiten": "0 Kapitel", "kapitel": 0}]


def test_seiten_bleiben_wie_bisher():
    edition, wsb = Buch(title="Edition C", total=219), Buch(title="Wuppertaler Studienbibel", total=381)
    t = ReadingTask(subject_id="f", title="Pflichtlektüre", unit="Seiten", total=600, buecher=[edition, wsb],
                    entries=[_eintrag(219, buch_id=edition.id), _eintrag(150, buch_id=wsb.id)])
    assert nachweis_zeilen(t) == [{"titel": "Edition C", "seiten": "219", "kapitel": None},
                                  {"titel": "Wuppertaler Studienbibel", "seiten": "150", "kapitel": None}]
    einzel = ReadingTask(subject_id="f", title="Skript lesen", unit="Seiten", total=136, entries=[_eintrag(5)])
    assert nachweis_zeilen(einzel) == [{"titel": "Skript lesen", "seiten": "5", "kapitel": None}]


def test_api_liefert_nachweis_zeilen_je_pensum():
    from fastapi.testclient import TestClient

    from lesenachweis_app.adapters.inbound.api import create_app
    from lesenachweis_app.application.services import ReadingService
    from tests.test_service import InMemoryRepo

    svc = ReadingService(InMemoryRepo(), today=lambda: TAG)
    t = svc.add_task("f", "Apostelgeschichte", "Kapitel", 28)
    svc.log_reading(t.id, 12)
    antwort = TestClient(create_app(svc)).get("/api/tasks").json()
    assert antwort[0]["nachweis"] == [{"titel": "Apostelgeschichte 1–12", "seiten": "12 Kapitel", "kapitel": 12}]
