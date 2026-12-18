"""Kompositionswurzel: hier werden Adapter und Anwendung verdrahtet."""
import os
import threading
from pathlib import Path

from kommentare_app.adapters.inbound.api import create_app
from kommentare_app.adapters.outbound.bibel_client import HttpBibelVerweise, NullBibelVerweise
from kommentare_app.adapters.outbound.json_repository import JsonQuellenRepository
from kommentare_app.adapters.outbound.sqlite_repository import SqliteEintraegeRepository
from kommentare_app.adapters.outbound.matthew_henry import HelloAoKlient, alle_eintraege
from kommentare_app.adapters.outbound.registration import register_with_kern
from kommentare_app.application.services import KommentarService

NAME = "kommentare"

data_dir = Path(os.getenv("DATA_DIR") or Path(__file__).resolve().parents[1] / "data")
bibel_url = os.getenv("BIBEL_URL")
kern_url = os.getenv("KERN_URL")                          # z. B. http://kern:8000, dann meldet sich der Dienst selbst an
own_url = os.getenv("SERVICE_URL") or f"http://{NAME}:8000"

quellen_repo = JsonQuellenRepository(data_dir / "quellen.json")
eintraege_repo = SqliteEintraegeRepository(data_dir / "eintraege.json")   # eintraege.db, übernimmt eine alte .json
verweise = HttpBibelVerweise(bibel_url) if bibel_url else NullBibelVerweise()
matthew_henry_klient = HelloAoKlient()
app = create_app(KommentarService(quellen_repo, eintraege_repo, verweise),
                 matthew_henry_import=lambda buecher: alle_eintraege(matthew_henry_klient, buecher))

if kern_url:
    threading.Thread(target=register_with_kern, args=(kern_url, NAME, own_url), daemon=True).start()
