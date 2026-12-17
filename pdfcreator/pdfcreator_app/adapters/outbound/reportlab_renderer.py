"""Ausgehender Adapter: schreibt Text per reportlab auf eine Overlay-Seite und legt sie mit pypdf über die
Vorlage. Liest auch den reinen Text einer PDF (für den KI-Vorschlag bei neuen Vorlagen)."""
from __future__ import annotations

import io


from pdfcreator_app.application.ports import PdfRenderer
from pdfcreator_app.domain.models import Feld


SCHRIFT = "Helvetica"
MIN_GROESSE_EINZEILIG = 7.0   # bis hierhin wird eine Zeile nur kleiner, danach umbrochen
MIN_GROESSE = 5.0             # kleiner wird nie geschrieben
ZEILENABSTAND = 1.12          # Zeilenhöhe = Schriftgröße × dieser Faktor


def _umbrechen(text: str, groesse: float, breite: float) -> list[str] | None:
    """Bricht an Leerzeichen so um, dass jede Zeile in `breite` passt. None, wenn ein einzelnes Wort zu lang ist."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    zeilen: list[str] = []
    aktuell = ""
    for wort in text.split():
        probe = f"{aktuell} {wort}" if aktuell else wort
        if stringWidth(probe, SCHRIFT, groesse) <= breite:
            aktuell = probe
            continue
        if not aktuell or stringWidth(wort, SCHRIFT, groesse) > breite:
            return None
        zeilen.append(aktuell)
        aktuell = wort
    if aktuell:
        zeilen.append(aktuell)
    return zeilen


def einpassen(text: str, feld: Feld) -> tuple[float, list[str]]:
    """Schriftgröße und Zeilen, mit denen `text` vollständig in das Feld passt: erst eine Zeile und kleinere Schrift
    (bis MIN_GROESSE_EINZEILIG), dann Umbruch auf so viele Zeilen, wie die Zellenhöhe erlaubt (bis MIN_GROESSE).
    Passt es selbst so nicht, wird es in der kleinsten Größe geschrieben (eher zu klein als abgeschnitten)."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    if feld.breite is None or stringWidth(text, SCHRIFT, feld.groesse) <= feld.breite:
        return feld.groesse, [text]
    groesse = feld.groesse
    while groesse > MIN_GROESSE_EINZEILIG:
        groesse = round(groesse - 0.25, 2)
        if stringWidth(text, SCHRIFT, groesse) <= feld.breite:
            return groesse, [text]
    if feld.hoehe:
        groesse = min(feld.groesse, feld.hoehe / (2 * ZEILENABSTAND))
        while groesse >= MIN_GROESSE:
            zeilen = _umbrechen(text, groesse, feld.breite)
            if zeilen and len(zeilen) * groesse * ZEILENABSTAND <= feld.hoehe:
                return groesse, zeilen
            groesse = round(groesse - 0.25, 2)
    # Notlösung: eine Zeile, so klein wie nötig, damit nichts über den Rand läuft
    return min(MIN_GROESSE_EINZEILIG, feld.groesse * feld.breite / stringWidth(text, SCHRIFT, feld.groesse)), [text]


def _schreibe(c: canvas.Canvas, feld: Feld, text: str) -> None:
    groesse, zeilen = einpassen(text, feld)
    c.setFont(SCHRIFT, groesse)
    abstand = groesse * ZEILENABSTAND
    # Mehrere Zeilen um die Mitte der einzeiligen Schrift herum anordnen (ca. 0,35 × Größe über der Grundlinie)
    mitte = feld.y + 0.35 * feld.groesse
    y = mitte + (len(zeilen) - 1) * abstand / 2 - 0.35 * groesse
    for zeile in zeilen:
        if feld.zentriert:
            c.drawCentredString(feld.x, y, zeile)
        else:
            c.drawString(feld.x, y, zeile)
        y -= abstand


class ReportlabPdfRenderer(PdfRenderer):
    def fuelle(self, vorlage_pdf: bytes, werte: dict[str, str], felder: list[Feld], titel: str | None = None) -> bytes:
        from pypdf import PdfReader, PdfWriter
        from reportlab.pdfgen import canvas
        reader = PdfReader(io.BytesIO(vorlage_pdf))
        schreiber = PdfWriter()

        # Je Seite ein Overlay mit genau den Feldern, die auf diese Seite gehören.
        for seiten_index, seite in enumerate(reader.pages):
            box = seite.mediabox
            puffer = io.BytesIO()
            c = canvas.Canvas(puffer, pagesize=(float(box.width), float(box.height)))
            for feld in felder:
                if feld.seite != seiten_index:
                    continue
                text = werte.get(feld.schluessel, "")
                if text:
                    _schreibe(c, feld, text)
            c.save()
            puffer.seek(0)
            overlay_seite = PdfReader(puffer).pages[0]
            # Erst in den Writer übernehmen, dann mischen: pypdf 7 erlaubt merge_page nur auf Seiten,
            # die schon einem Writer gehören (sonst DeprecationError).
            schreiber.add_page(seite)
            schreiber.pages[-1].merge_page(overlay_seite)

        # Der Writer übernimmt die Angaben der Vorlage („Dokument14“, Autor) nicht, nur unseren Titel.
        if titel:
            schreiber.add_metadata({"/Title": titel})
        ausgabe = io.BytesIO()
        schreiber.write(ausgabe)
        return ausgabe.getvalue()

    def text_auslesen(self, pdf: bytes) -> str:
        from pypdf import PdfReader, PdfWriter
        reader = PdfReader(io.BytesIO(pdf))
        return "\n".join(seite.extract_text() or "" for seite in reader.pages).strip()
