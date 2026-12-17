"""Kompositionswurzel: hier werden Adapter und Anwendung verdrahtet."""
import os
import threading
from pathlib import Path

from notizen_app.adapters.inbound.api import create_app
from notizen_app.adapters.outbound.bibel_client import HttpBibelVerweise, NullBibelVerweise
from notizen_app.adapters.outbound.json_repository import JsonKommentarRepository
from notizen_app.adapters.outbound.registration import register_with_kern
from notizen_app.application.services import NotizenService

NAME = "notizen"

data_file = Path(os.getenv("DATA_FILE") or Path(__file__).resolve().parents[1] / "data" / "kommentare.json")
kern_url = os.getenv("KERN_URL")                          # z. B. http://kern:8000, dann meldet sich der Dienst selbst an
own_url = os.getenv("SERVICE_URL") or f"http://{NAME}:8000"
# Der Bibel-Dienst läuft im selben Docker-Netz, direkter Aufruf statt über den Kern (der Login verlangt).
bibel_url = os.getenv("BIBEL_URL")

repo = JsonKommentarRepository(data_file)
verweise = HttpBibelVerweise(bibel_url) if bibel_url else NullBibelVerweise()
app = create_app(NotizenService(repo, verweise))

if kern_url:
    threading.Thread(target=register_with_kern, args=(kern_url, NAME, own_url), daemon=True).start()
