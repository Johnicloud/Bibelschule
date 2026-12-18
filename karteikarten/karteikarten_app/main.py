"""Kompositionswurzel: hier werden Adapter und Anwendung verdrahtet."""
import os
from pathlib import Path

from karteikarten_app.adapters.inbound.api import create_app
from karteikarten_app.adapters.outbound.event_publishers import NullPublisher, WebhookPublisher
from karteikarten_app.adapters.outbound.json_repository import JsonDeckRepository
from karteikarten_app.adapters.outbound.print_renderer import ReportlabPrintRenderer
from karteikarten_app.application.services import FlashcardService

data_file = Path(os.getenv("DATA_FILE") or Path(__file__).resolve().parents[1] / "data" / "decks.json")
service_url = os.getenv("EXTERNAL_SERVICE_URL")

repo = JsonDeckRepository(data_file)
events = WebhookPublisher(service_url, os.getenv("EXTERNAL_SERVICE_TOKEN")) if service_url else NullPublisher()
app = create_app(FlashcardService(repo, events, ReportlabPrintRenderer()))
