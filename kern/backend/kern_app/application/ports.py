"""Ports: so sieht der Kern seine Umwelt."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from kern_app.domain.models import Account, Subject


class SubjectRepository(ABC):
    """Ausgehender Port: Speicher der Fächer."""
    @abstractmethod
    def list(self) -> list[Subject]: ...

    @abstractmethod
    def get(self, subject_id: str) -> Subject | None: ...

    @abstractmethod
    def save(self, subject: Subject) -> None: ...

    @abstractmethod
    def delete(self, subject_id: str) -> None: ...


class AccountRepository(ABC):
    """Ausgehender Port: Speicher der Konten (nur Zugang, keine Datentrennung)."""
    @abstractmethod
    def list(self) -> list[Account]: ...

    @abstractmethod
    def get_by_username(self, username: str) -> Account | None: ...

    @abstractmethod
    def save(self, account: Account) -> None: ...


@dataclass
class Sitzung:
    account_id: str
    erstellt: float                  # Unix-Zeit der Anmeldung (höchstens 90 Tage gültig)
    sid: str | None = None           # Authentik-Sitzung (OIDC `sid`), für den Rückkanal
    bestaetigt: float | None = None  # letzte echte Anmeldung/Bestätigung (heikle Aktionen)
    refresh_token: str = ""          # für das tägliche Lebenszeichen bei Authentik
    lebenszeichen: float = 0.0       # letzter Refresh-Token-Tausch


class SessionStore(ABC):
    """Ausgehender Port: angemeldete Sitzungen (Token -> Konto-ID). Dauerhaft (übersteht Neustarts),
    30 Tage gleitend, höchstens 90 Tage (Adapter: sqlite_session_store.py)."""
    @abstractmethod
    def create(self, account_id: str, sid: str | None = None, bestaetigt: float | None = None) -> str: ...

    @abstractmethod
    def get(self, token: str) -> Sitzung | None:
        """Gültige Sitzung (zählt als Benutzung und schiebt die Frist weiter) oder None."""

    @abstractmethod
    def account_id_for(self, token: str) -> str | None: ...

    @abstractmethod
    def set_bestaetigt(self, token: str, zeit: float) -> None: ...

    @abstractmethod
    def set_oidc(self, token: str, *, sid: str | None = None, refresh_token: str | None = None,
                 lebenszeichen: float | None = None, bestaetigt: float | None = None) -> None:
        """OIDC-Stand der Sitzung ändern (nur die übergebenen Felder)."""

    @abstractmethod
    def delete(self, token: str) -> None: ...

    @abstractmethod
    def delete_for_account(self, account_id: str) -> None:
        """Alle Sitzungen eines Kontos beenden."""

    @abstractmethod
    def delete_for_sid(self, sid: str) -> int:
        """Alle Sitzungen zu einer Authentik-Sitzung beenden (Back-Channel-Logout). Liefert die Anzahl."""


@dataclass
class OidcErgebnis:
    """Geprüfte Claims des ID-Tokens (Signatur, Aussteller, Zielgruppe, Ablauf schon geprüft)."""
    claims: dict[str, Any]
    id_token: str
    refresh_token: str = ""


class AnbieterNichtErreichbar(Exception):
    """Authentik antwortet nicht (Netz, Neustart). Kein Grund, jemanden abzumelden."""


class OidcAnbieter(ABC):
    """Ausgehender Port: der Identitätsanbieter (Authentik 212). Umsetzung: adapters/outbound/oidc_http.py
    (übernommen aus app-kern, damit die Regeln überall gleich sind)."""
    @property
    @abstractmethod
    def aussteller(self) -> str: ...

    @abstractmethod
    def anmelde_url(self, state: str, nonce: str, code_challenge: str, redirect_uri: str,
                    erzwingen: bool = False) -> str:
        """erzwingen=True: Authentik fragt neu (prompt=login, max_age=0), für heikle Aktionen."""

    @abstractmethod
    def code_einloesen(self, code: str, code_verifier: str, redirect_uri: str) -> OidcErgebnis: ...

    @abstractmethod
    def erneuern(self, refresh_token: str) -> str | None:
        """Neues Refresh-Token; None = Sitzung bei Authentik beendet. AnbieterNichtErreichbar bei Netzfehler."""

    @abstractmethod
    def abmelde_token_pruefen(self, logout_token: str) -> dict[str, Any]: ...

    @abstractmethod
    def konto_url(self) -> str | None: ...


class ServiceGateway(ABC):
    """Ausgehender Port: das Dienstverzeichnis und der Draht zu den Diensten.

    Jeder Dienst erfüllt denselben kleinen Vertrag:
      GET    /api/health                      lebt der Dienst?
      PUT    /api/subjects/{id}   {name}      Fach anlegen/umbenennen
      DELETE /api/subjects/{id}               Daten des Fachs löschen
      GET    /api/subjects/{id}/status        Kennzahlen des Fachs für die Übersicht
      GET    /api/manifest                    Steckbrief: name, label, panel, status-Felder
      GET    /api/subjects                    (optional) vorhandene Fächer, die der Kern übernehmen darf
    """
    @abstractmethod
    def names(self) -> list[str]: ...

    @abstractmethod
    def register(self, name: str, url: str) -> None:
        """Nimmt einen Dienst ins Verzeichnis auf (merkt sich ihn dauerhaft)."""

    @abstractmethod
    def manifest(self, service: str, live: bool = True) -> dict:
        """Steckbrief des Dienstes (label, panel, status). live=False nimmt nur den gemerkten."""

    @abstractmethod
    def list_subjects(self, service: str) -> list[dict] | None:
        """Fächer, die der Dienst schon hat ([{id, name}]); None, wenn er das nicht anbietet oder nicht erreichbar ist."""

    @abstractmethod
    def online(self, service: str) -> bool: ...

    @abstractmethod
    def put_subject(self, service: str, subject_id: str, name: str) -> bool: ...

    @abstractmethod
    def delete_subject(self, service: str, subject_id: str) -> bool: ...

    @abstractmethod
    def status(self, service: str, subject_id: str) -> dict | None: ...

    @abstractmethod
    def forward(self, service: str, method: str, path: str, query: str, body: bytes,
                content_type: str | None, range_header: str | None = None) -> tuple[int, bytes, str, dict[str, str]]:
        """(Status, Inhalt, Content-Type, weitere Antwort-Header). Die weiteren Header sind nur die, die Audio/Video
        zum Spulen brauchen (Accept-Ranges, Content-Range); `range_header` wird an den Dienst weitergereicht."""
