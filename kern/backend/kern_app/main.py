"""Kompositionswurzel: hier werden Adapter und Anwendung verdrahtet."""
import logging
import os
import threading
import time
from pathlib import Path

from kern_app.adapters.inbound.api import create_app
from kern_app.adapters.outbound.http_gateway import HttpServiceGateway, parse_services
from kern_app.adapters.outbound.json_account_repository import JsonAccountRepository
from kern_app.adapters.outbound.json_repository import JsonSubjectRepository
from kern_app.adapters.outbound.sqlite_session_store import SqliteSessionStore
from kern_app.application.anmelde_service import AnmeldeService
from kern_app.application.auth_service import AuthService
from kern_app.application.services import SubjectService

log = logging.getLogger("kern")

data_dir = Path(os.getenv("DATA_FILE") or Path(__file__).resolve().parents[1] / "data" / "subjects.json").parent
data_file = data_dir / "subjects.json"
accounts_file = data_dir / "accounts.json"
# Fest eingetragene Dienste (Name=URL, mit Komma getrennt). Weitere Dienste melden sich selbst an (POST /api/registry).
services = parse_services(os.getenv("SERVICES", ""))

gateway = HttpServiceGateway(services, registry_file=data_dir / "registry.json")
# Dienststatus 30 s zwischenspeichern (danach im Hintergrund erneuern), damit Start- und Fachseite nicht auf
# langsame oder fehlende Dienste warten. Messung und Grund: docs/40-dienste/171-bibelschule.md (Proxmox-Repo).
subjects = SubjectService(JsonSubjectRepository(data_file), gateway, status_ttl=float(os.getenv("STATUS_TTL", "30")))
auth = AuthService(JsonAccountRepository(accounts_file), SqliteSessionStore(
    data_dir / "sitzungen.db", leerlauf_tage=float(os.getenv("SITZUNG_LEERLAUF_TAGE", "30")),
    hoechst_tage=float(os.getenv("SITZUNG_HOECHST_TAGE", "90"))))


def _oidc_anbieter():
    """Authentik 212 (Proxmox-Repo docs/40-dienste/171-bibelschule.md). Ohne OIDC_AUSSTELLER: nur Notzugang."""
    aussteller = os.getenv("OIDC_AUSSTELLER", "").strip()
    if not aussteller:
        return None
    from kern_app.adapters.outbound.oidc_http import HttpOidcAnbieter   # erst hier: braucht httpx und PyJWT
    datei = os.getenv("OIDC_CLIENT_SECRET_DATEI", "/run/secrets/oidc_client_secret")
    secret = os.getenv("OIDC_CLIENT_SECRET") or Path(datei).read_text("utf-8").strip()
    return HttpOidcAnbieter(aussteller, os.getenv("OIDC_CLIENT_ID", "bibelschule"), secret)


def _dienst_zugaenge():
    """Bearer-Tokens für Maschinen, nur lesen (application/dienst_zugang.py). Ohne Datei: aus."""
    from kern_app.application.dienst_zugang import zugaenge_lesen
    datei = Path(os.getenv("DIENST_ZUGAENGE_DATEI", "/run/secrets/dienst_zugaenge"))
    if not datei.is_file():
        return []
    zugaenge = zugaenge_lesen(datei.read_text("utf-8"))
    for z in zugaenge:
        if auth.accounts.get_by_username(z.konto) is None:
            log.warning("Dienst-Zugang %s: Konto %r gibt es nicht, Zugang bleibt gesperrt.", z.name, z.konto)
    return zugaenge


anbieter = _oidc_anbieter()
anmeldung = AnmeldeService(anbieter, auth.accounts, auth.sessions,
                           adressen=os.getenv("OIDC_ADRESSEN", "").split(","))
# Notzugang (Passwort + Code wie früher): ohne Authentik immer, mit Authentik nur bei NOTZUGANG=an.
notzugang = anbieter is None or os.getenv("NOTZUGANG", "aus").lower() in ("an", "1", "ja", "true")
if anbieter is not None and not anmeldung.eingerichtet:
    log.warning("OIDC_AUSSTELLER gesetzt, aber OIDC_ADRESSEN fehlt: Anmeldung über Authentik ist aus.")
app = create_app(subjects, auth, anmeldung, notzugang=notzugang, dienst_zugaenge=_dienst_zugaenge())


def _sync_when_services_are_up(tries: int = 20, pause: float = 3.0) -> None:
    """Beim Start laufen die Dienste oft noch hoch: abgleichen, bis alle die Fächer kennen."""
    for _ in range(tries):
        result = subjects.sync()
        if all(result.values()):  # (auch bei leerem Verzeichnis: dann ist nichts zu tun)
            log.info("Alle Dienste kennen die Fächer: %s", result)
            return
        time.sleep(pause)
    log.warning("Abgleich unvollständig, später POST /api/sync aufrufen: %s", result)


# KERN_START_ABGLEICH=aus: im gemeinsamen Prozess (server/) haben die Dienste ihre Fächer schon in ihren Daten, und
# Abgleich und Statusabfrage beim Start würden alle Dienste auf einmal laden. „Dienste abgleichen“ (POST /api/sync)
# bleibt möglich.
if os.getenv("KERN_START_ABGLEICH", "an").lower() not in ("aus", "0", "nein", "false"):
    threading.Thread(target=_sync_when_services_are_up, daemon=True).start()
    # Dienststatus gleich beim Start einmal holen, damit schon die erste Anfrage aus dem Zwischenspeicher kommt.
    threading.Thread(target=subjects.services_status, daemon=True).start()
