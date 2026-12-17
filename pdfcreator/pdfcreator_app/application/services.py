"""Anwendungsfälle. Kennen nur Domäne und Ports, nicht reportlab/pypdf/Ollama direkt."""
from pdfcreator_app.application.ports import DateiSpeicher, PdfRenderer, TextKI, VorlageRepository
from pdfcreator_app.domain.errors import InvalidInput, NotFound
from pdfcreator_app.domain.models import MAX_BUECHER, Vorlage
from pdfcreator_app.domain.standard_vorlage import STANDARD_VORLAGE_ID


def _clean(text: str, feld: str) -> str:
    text = (text or "").strip()
    if not text:
        raise InvalidInput(f"{feld} darf nicht leer sein.")
    return text


VERBOTEN_IM_DATEINAMEN = '/\\:*?"<>|'


def dateiname(titel: str | None, standard: str = "ausgefuellt") -> str:
    """Dateiname aus dem Titel: Zeichen, die Windows/macOS/iOS nicht mögen, werden zu Leerzeichen, Umlaute und
    Gedankenstrich bleiben. Immer mit .pdf am Ende."""
    name = "".join(" " if z in VERBOTEN_IM_DATEINAMEN or ord(z) < 32 else z for z in (titel or ""))
    name = " ".join(name.split()).strip(". ")
    return f"{name or standard}.pdf"


def summenzeile(buecher: list[dict]) -> dict | None:
    """Bei mehr als einer Zeile in Kapiteln (Feld `kapitel` gesetzt) eine Summenzeile der Kapitel. Seiten werden
    nicht mitgezählt, Seiten und Kapitel lassen sich nicht addieren."""
    kapitel = [b["kapitel"] for b in buecher if isinstance(b.get("kapitel"), int)]
    if len(kapitel) < 2:
        return None
    return {"titel": "Summe Kapitel", "seiten": f"{sum(kapitel)} Kapitel"}


class PdfService:
    def __init__(self, vorlagen: VorlageRepository, dateien: DateiSpeicher, renderer: PdfRenderer,
                 ki: TextKI | None = None):
        self.vorlagen = vorlagen
        self.dateien = dateien
        self.renderer = renderer
        self.ki = ki

    def _vorlage(self, vorlage_id: str) -> Vorlage:
        vorlage = self.vorlagen.get(vorlage_id)
        if vorlage is None:
            raise NotFound("Vorlage nicht gefunden.")
        return vorlage

    def list_vorlagen(self) -> list[Vorlage]:
        return sorted(self.vorlagen.list(), key=lambda v: v.name.casefold())

    def hochladen(self, name: str, dateiname: str, inhalt: bytes) -> Vorlage:
        """Neue Vorlage ohne Felder (die trägt man danach von Hand ein); Ollama liefert dazu nur einen
        Textvorschlag, welche Angaben im Formular vorkommen – keine automatische Positionierung."""
        vorlage = Vorlage(name=_clean(name, "Der Name"), dateiname=_clean(dateiname, "Der Dateiname"))
        if self.ki is not None:
            try:
                text = self.renderer.text_auslesen(inhalt)
                vorlage.ki_vorschlag = self.ki.frage(
                    "Das ist der Text eines PDF-Formulars. Liste stichpunktartig auf, welche Angaben "
                    "darin ausgefüllt werden müssen (z. B. Name, Datum, Tabellen-Spalten):\n\n" + text
                ) if text else None
            except Exception as e:   # Ollama kann fehlen/nicht erreichbar sein – dann eben kein Vorschlag
                vorlage.ki_vorschlag = f"(Kein KI-Vorschlag: {e})"
        self.vorlagen.save(vorlage)
        self.dateien.speichere(vorlage.id, inhalt)
        return vorlage

    def delete(self, vorlage_id: str) -> None:
        if vorlage_id == STANDARD_VORLAGE_ID:
            raise InvalidInput("Die mitgelieferte Vorlage kann nicht gelöscht werden.")
        self._vorlage(vorlage_id)
        self.vorlagen.delete(vorlage_id)
        self.dateien.loesche(vorlage_id)

    def fuellen(self, vorlage_id: str, werte: dict[str, str], buecher: list[dict] | None = None,
                titel: str | None = None) -> bytes:
        vorlage = self._vorlage(vorlage_id)
        pdf = self.dateien.lies(vorlage_id)
        if pdf is None:
            raise NotFound("Die Datei der Vorlage fehlt.")
        alle_werte = dict(werte)
        if buecher and len(buecher) > MAX_BUECHER:
            raise InvalidInput(f"Das Formular hat nur Platz für {MAX_BUECHER} Bücher.")
        zeilen = list(buecher or [])
        summe = summenzeile(zeilen)
        if summe and len(zeilen) < MAX_BUECHER:
            zeilen.append(summe)
        for i, buch in enumerate(zeilen):
            alle_werte[f"buch_{i}_titel"] = str(buch.get("titel", ""))
            alle_werte[f"buch_{i}_seiten"] = str(buch.get("seiten", ""))
        return self.renderer.fuelle(pdf, alle_werte, vorlage.felder, titel=(titel or "").strip() or None)
