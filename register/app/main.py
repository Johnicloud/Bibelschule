"""Kompositionswurzel: hier werden Adapter und Anwendung verdrahtet."""
import logging
import os
from pathlib import Path

from app.adapters.inbound.api import create_app
from app.adapters.outbound.event_publishers import NullPublisher, WebhookPublisher
from app.adapters.outbound.json_repository import JsonRegisterRepository, JsonSteckbriefRepository
from app.application.services import RegisterService
from app.application.steckbrief import SteckbriefService

data_file = Path(os.getenv("DATA_FILE") or Path(__file__).resolve().parents[1] / "data" / "register.json")
service_url = os.getenv("EXTERNAL_SERVICE_URL")

repo = JsonRegisterRepository(data_file)
events = WebhookPublisher(service_url, os.getenv("EXTERNAL_SERVICE_TOKEN")) if service_url else NullPublisher()
service = RegisterService(repo, events)
service.migrate_legacy()   # alte Namen/Orte wandern in die Register „Namen“ und „Orte“
logging.getLogger("uvicorn.error").info("Register-Art: %s", service.migrate_art())   # personen/orte/allgemein
steckbrief = SteckbriefService(repo, JsonSteckbriefRepository(data_file.with_name("steckbrief.json")))
app = create_app(service, steckbrief)
