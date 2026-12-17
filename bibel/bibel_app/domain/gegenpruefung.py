"""Gegenprüfung des eingelesenen Bibeltextes gegen eine Tabelle mit der Versanzahl je Kapitel (Lösung B).

Die Kapitelgrenzen erkennt der PDF-Adapter am Schriftbild (große Kapitelzahl, siehe verse_extractor.py). Was
danach noch nicht stimmt, findet diese Prüfung:
- Kapitel ohne Vers 1: Ist der letzte Vers des vorigen Kapitels zu lang (Vers 1 hängt daran) und lässt er sich
  an GENAU EINER Satzgrenze teilen, wird er dort geteilt. Sonst kommt das Kapitel auf die Prüfliste.
- fehlende Verse mitten im Kapitel (Verszahl im Druck nicht erkannt, Text steckt im Vers davor),
- weniger Verse als in der Tabelle, fehlende oder überzählige Kapitel.
Alles, was nicht eindeutig zu lösen ist, steht danach auf der Prüfliste (Datei und GET /api/pruefliste)."""
import json
import re
from pathlib import Path
from statistics import median

from bibel_app.domain.bible import BOOKS, Stelle
from bibel_app.domain.models import Vers

_TABELLE = Path(__file__).with_name("versanzahl_schlachter.json")
_SATZGRENZE = re.compile(r"(?<=[.!?«»])\s+(?=[A-ZÄÖÜ»„])")


def versanzahl_tabelle() -> dict[str, list[int]]:
    return json.loads(_TABELLE.read_text("utf-8"))["versanzahl"]


def eintrag(buch_index: int, kapitel: int | None, vers: int | None, art: str, text: str) -> dict:
    stelle = BOOKS[buch_index].short + (f" {kapitel}" if kapitel else "") + (f",{vers}" if kapitel and vers else "")
    return {"stelle": stelle, "buch": BOOKS[buch_index].short, "kapitel": kapitel, "vers": vers, "art": art,
            "text": text}


def gegenpruefen(verse: list[Vers], tabelle: dict[str, list[int]] | None = None) -> tuple[list[Vers], list[dict]]:
    """Prüft (und repariert, wo eindeutig) die Verse. Gibt die ggf. geänderten Verse und die Prüfliste zurück."""
    tabelle = versanzahl_tabelle() if tabelle is None else tabelle
    pruef: list[dict] = []
    nach_buch: dict[int, dict[int, list[Vers]]] = {}
    for v in verse:
        nach_buch.setdefault(v.buch_index, {}).setdefault(v.kapitel, []).append(v)

    for b, kapitel in sorted(nach_buch.items()):
        soll = tabelle.get(BOOKS[b].short, [])
        laengen = [len(v.text) for vs in kapitel.values() for v in vs]
        typisch = median(laengen) if laengen else 0
        for k in sorted(kapitel):
            vs = sorted(kapitel[k], key=lambda v: v.vers)
            kapitel[k] = vs
            if vs[0].vers != 1:
                vorige = kapitel.get(k - 1)
                getrennt = False
                if vorige:
                    letzter = vorige[-1]
                    teile = _SATZGRENZE.split(letzter.text)
                    soll_vorher = soll[k - 2] if 0 <= k - 2 < len(soll) else None
                    passt = soll_vorher is None or letzter.vers == soll_vorher
                    if passt and len(letzter.text) > 2 * typisch and len(teile) == 2:
                        letzter.text = teile[0].strip()
                        vs.insert(0, Vers(buch_index=b, kapitel=k, vers=1, text=teile[1].strip(),
                                          id=Stelle(b, k, 1).format()))
                        pruef.append(eintrag(b, k, 1, "getrennt", f"Vers 1 vom Ende von {BOOKS[b].short} {k - 1},"
                                             f"{letzter.vers} abgetrennt (eindeutige Satzgrenze) – bitte ansehen."))
                        getrennt = True
                if not getrennt:
                    hinweis = (f"Vers 1 fehlt; er steckt vermutlich am Ende von {BOOKS[b].short} {k - 1},"
                               f"{vorige[-1].vers}." if vorige else "Vers 1 fehlt.")
                    pruef.append(eintrag(b, k, 1, "vers1-fehlt", hinweis))
            nummern = [v.vers for v in vs]
            for n in range(1, nummern[-1]):
                if n not in nummern and n != 1:
                    pruef.append(eintrag(b, k, n, "vers-fehlt", f"Vers {n} fehlt; sein Text steckt vermutlich "
                                                                f"im Vers davor."))
            if k - 1 < len(soll) and nummern[-1] < soll[k - 1]:
                pruef.append(eintrag(b, k, None, "zu-wenig", f"{nummern[-1]} statt {soll[k - 1]} Verse."))
        if soll:
            fehlend = [k for k in range(1, len(soll) + 1) if k not in kapitel]
            zuviel = [k for k in kapitel if k > len(soll)]
            for k in fehlend:
                pruef.append(eintrag(b, k, None, "kapitel-fehlt", "Kapitel fehlt ganz."))
            for k in zuviel:
                pruef.append(eintrag(b, k, None, "kapitel-zuviel", f"{BOOKS[b].short} hat nur {len(soll)} Kapitel."))
    for b, buch in enumerate(BOOKS):
        if b not in nach_buch and tabelle.get(buch.short):
            pruef.append(eintrag(b, 1, None, "buch-fehlt", f"{buch.name} fehlt ganz (Startseite im Index prüfen)."))
    ergebnis = [v for b in sorted(nach_buch) for k in sorted(nach_buch[b]) for v in nach_buch[b][k]]
    return ergebnis, pruef
