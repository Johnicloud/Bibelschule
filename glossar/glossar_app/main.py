"""Kompositionswurzel: hier werden Adapter und Anwendung verdrahtet."""
import os
import threading
from pathlib import Path

from glossar_app.adapters.inbound.api import create_app
from glossar_app.adapters.outbound.bibel_client import HttpBibelVerweise, NullBibelVerweise
from glossar_app.adapters.outbound.json_repository import JsonGlossarRepository, JsonKategorienRepository
from glossar_app.adapters.outbound.registration import register_with_kern
from glossar_app.application.services import GlossarService

NAME = "glossar"

data_file = Path(os.getenv("DATA_FILE") or Path(__file__).resolve().parents[1] / "data" / "eintraege.json")
bibel_url = os.getenv("BIBEL_URL")
kern_url = os.getenv("KERN_URL")                          # z. B. http://kern:8000, dann meldet sich der Dienst selbst an
own_url = os.getenv("SERVICE_URL") or f"http://{NAME}:8000"

repo = JsonGlossarRepository(data_file)
verweise = HttpBibelVerweise(bibel_url) if bibel_url else NullBibelVerweise()
kategorien = JsonKategorienRepository(data_file.with_name("kategorien.json"))
app = create_app(GlossarService(repo, verweise, kategorien))

if kern_url:
    threading.Thread(target=register_with_kern, args=(kern_url, NAME, own_url), daemon=True).start()
