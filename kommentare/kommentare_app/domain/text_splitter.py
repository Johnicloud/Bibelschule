"""Teilt eingefügten Kommentartext an Versnummer-Marken in einzelne Stücke – reine
Textbearbeitung, keine KI (wie die Fragen-Erkennung im Skripte-Dienst, dessen domain/fragen.py).
Der Nutzer tippt den Text selbst oder fügt ihn aus einem eigenen Buch ein; dieser Baustein
erkennt nur die Struktur, holt sich den Text nirgendwo selbst."""
from __future__ import annotations

import re

_MARKER = re.compile(r"^(\d{1,3})(?:\s*[-–]\s*(\d{1,3}))?[.:)]\s*(.*)$")
_MAX_SPRUNG = 20  # wie bei der Bibel-Vers-Erkennung: ein größerer Sprung ist meist keine Versnummer (z. B. eine Jahreszahl am Zeilenanfang)


def spalte(text: str) -> list[tuple[int, int, str]]:
    """Gibt (vers_von, vers_bis, text) je erkanntem Stück zurück. Eine Zeile beginnt ein neues
    Stück, wenn sie mit einer Zahl + Trennzeichen (".", ":", ")", auch als Bereich "16-18.")
    anfängt UND die Zahl plausibel auf die vorige folgt (nicht kleiner, nicht mehr als
    `_MAX_SPRUNG` größer) – sonst gilt die Zeile als Fortsetzung des laufenden Stücks.
    Ohne jeden Marker kommt der ganze Text als EIN Stück zurück (vers_von=vers_bis=0, der Nutzer
    trägt die Nummer in der Vorschau selbst ein)."""
    stuecke: list[list] = []  # je Eintrag: [von, bis, [Zeilen]]
    voriger = 0
    for rohzeile in text.strip().splitlines():
        zeile = rohzeile.strip()
        treffer = _MARKER.match(zeile)
        von = int(treffer.group(1)) if treffer else None
        plausibel = treffer is not None and von >= voriger and von - voriger <= _MAX_SPRUNG
        if plausibel:
            bis = int(treffer.group(2)) if treffer.group(2) else von
            rest = treffer.group(3)
            stuecke.append([von, bis, [rest] if rest else []])
            voriger = von
        elif stuecke:
            stuecke[-1][2].append(rohzeile)
        elif zeile:
            stuecke.append([0, 0, [rohzeile]])

    ergebnis = []
    for von, bis, teile in stuecke:
        stueck_text = "\n".join(teile).strip()
        if stueck_text:
            ergebnis.append((von, bis, stueck_text))
    return ergebnis
