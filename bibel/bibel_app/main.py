"""Kompositionswurzel: hier werden Adapter und Anwendung verdrahtet."""
import os
import threading
from pathlib import Path

from bibel_app.adapters.inbound.api import create_app
from bibel_app.adapters.outbound.file_repository import FileSystemDateiSpeicher
from bibel_app.adapters.outbound.fraktur_ocr import OcrmypdfFrakturTexterkennung
from bibel_app.adapters.outbound.json_repository import JsonIndexRepository, JsonVerweisRepository
from bibel_app.adapters.outbound.sqlite_vers_repository import SqliteVersRepository
from bibel_app.adapters.outbound.pdf_text import PypdfText
from bibel_app.adapters.outbound.registration import register_with_kern
from bibel_app.adapters.outbound.textdatei_quelle import TextdateiBibeltextQuelle
from bibel_app.adapters.outbound.verse_extractor import PyMuPdfVerseExtractor
from bibel_app.application.services import BibelService

NAME = "bibel"

data_dir = Path(os.getenv("DATA_DIR") or Path(__file__).resolve().parents[1] / "data")
kern_url = os.getenv("KERN_URL")                          # z. B. http://kern:8000, dann meldet sich der Dienst selbst an
own_url = os.getenv("SERVICE_URL") or f"http://{NAME}:8000"

index_repo = JsonIndexRepository(data_dir / "index.json")
verse_repo = SqliteVersRepository(data_dir / "verse.json")   # liest verse.db, baut sie bei Bedarf aus verse.json
verweis_repo = JsonVerweisRepository(data_dir / "verweise.json")
dateien = FileSystemDateiSpeicher(data_dir / "bibel.pdf")

# Woher der Bibeltext kommt (Port BibeltextQuelle): "pdf" (Standard) = die aus der hinterlegten PDF gelesenen
# Verse; "textdatei" = eine fertige Datei (Buch<TAB>Kapitel<TAB>Vers<TAB>Text), z. B. eine andere Übersetzung.
# Alle Aufrufer (Oberfläche, schnelllesen, fragenki …) merken davon nichts, sie sprechen nur mit der API.
if os.getenv("BIBELTEXT_QUELLE", "pdf") == "textdatei":
    quelle = TextdateiBibeltextQuelle(Path(os.getenv("BIBELTEXT_DATEI") or data_dir / "bibeltext.tsv"),
                                      os.getenv("BIBELTEXT_NAME") or "Textdatei")
else:
    quelle = verse_repo
service = BibelService(index_repo, dateien, PypdfText(), verse_repo, PyMuPdfVerseExtractor(), verweis_repo,
                       OcrmypdfFrakturTexterkennung(), quelle)
app = create_app(service)

if kern_url:
    threading.Thread(target=register_with_kern, args=(kern_url, NAME, own_url), daemon=True).start()
