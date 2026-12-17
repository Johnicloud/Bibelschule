"""Die mitgelieferte Vorlage „Lesenachweis Pflichtlektüre“ (Bibelseminar Eben-Ezer). Positionen von Hand aus dem
PDF vermessen (pdfplumber, Seite 595 x 842 Punkte, A4). Neue/andere Vorlagen bekommen ihre Felder nicht automatisch
vermessen – dafür gibt es den Ollama-Textvorschlag (siehe TextKI), die Positionen trägt man danach von Hand ein."""
from pdfcreator_app.domain.models import MAX_BUECHER, Feld, Vorlage

STANDARD_VORLAGE_ID = "lesenachweis-pflichtlektuere"


# Unter- und Oberkante der sechs Tabellenzeilen (PDF-Punkte von unten), aus den Rechtecken der Vorlage gelesen.
# Spalten: Titel 57–431, Seiten 431–519.
_ZEILEN = [(340, 361), (320, 340), (300, 320), (279, 300), (259, 279), (239, 259)]


def _buch_felder() -> list[Feld]:
    felder = []
    for i, (unten, oben) in enumerate(_ZEILEN[:MAX_BUECHER]):
        hoehe = oben - unten
        y = round(unten + hoehe / 2 - 3.5, 1)   # Grundlinie, damit 10-Punkt-Schrift mittig in der Zelle steht
        felder.append(Feld(schluessel=f"buch_{i}_titel", seite=0, x=63, y=y, groesse=10,
                           breite=364, hoehe=hoehe - 1.5))
        felder.append(Feld(schluessel=f"buch_{i}_seiten", seite=0, x=475, y=y, groesse=10,
                           breite=82, hoehe=hoehe - 1.5, zentriert=True))
    return felder


def standard_vorlage() -> Vorlage:
    return Vorlage(
        id=STANDARD_VORLAGE_ID,
        name="Lesenachweis Pflichtlektüre",
        dateiname="lesenachweis_pflichtlektuere.pdf",
        felder=[
            # Linien hinter Fach/Name/Gemeinde reichen bis etwa x = 311 (Text ab 168, also 140 Punkte mit Rand)
            Feld(schluessel="fach", seite=0, x=168, y=555.9, breite=140),
            Feld(schluessel="name", seite=0, x=168, y=512.9, breite=140),
            Feld(schluessel="gemeinde", seite=0, x=168, y=483.9, breite=140),
            *_buch_felder(),
        ],
    )
