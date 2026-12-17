"""Ausgehender Adapter: roher Text einer PDF-Datei (pypdf), wie beim pdfcreator-Dienst."""
from __future__ import annotations

import io


from aufgabenleser_app.application.ports import PdfText


class PypdfText(PdfText):
    def text_auslesen(self, pdf: bytes) -> str:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(pdf))
        return "\n".join(seite.extract_text() or "" for seite in reader.pages).strip()
