"""Kompositionswurzel: hier werden Adapter und Anwendung verdrahtet."""
import logging
import os
from pathlib import Path

from app.adapters.inbound.api import create_app
from app.adapters.outbound.event_publishers import NullPublisher, WebhookPublisher
from app.adapters.outbound.json_repository import JsonBeziehungenRepository, JsonRegisterRepository, JsonSteckbriefRepository
from app.application.services import RegisterService
from app.application.beziehungen import BeziehungenService
from app.application.steckbrief import SteckbriefService

data_file = Path(os.getenv("DATA_FILE") or Path(__file__).resolve().parents[1] / "data" / "register.json")
service_url = os.getenv("EXTERNAL_SERVICE_URL")

repo = JsonRegisterRepository(data_file)
events = WebhookPublisher(service_url, os.getenv("EXTERNAL_SERVICE_TOKEN")) if service_url else NullPublisher()
service = RegisterService(repo, events)
service.migrate_legacy()   # alte Namen/Orte wandern in die Register „Namen“ und „Orte“
logging.getLogger("uvicorn.error").info("Register-Art: %s", service.migrate_art())   # personen/orte/allgemein
felder = JsonSteckbriefRepository(data_file.with_name("steckbrief.json"))
steckbrief = SteckbriefService(repo, felder)
beziehungen = BeziehungenService(repo, JsonBeziehungenRepository(data_file.with_name("beziehungen.json")))
# früheres Feld „Familie und Beziehungen“ (nur eine Richtung) -> echte Beziehungen mit Gegenrichtung
logging.getLogger("uvicorn.error").info("Beziehungen aus altem Feld: %s", beziehungen.migrate_feld(felder))
steckbrief.beziehungen_texte = beziehungen.texte
app = create_app(service, steckbrief, beziehungen)
