"""Ports: so sieht die Anwendung ihre Umwelt."""
from __future__ import annotations  # Methoden heißen `list`; ohne das wäre `list[...]` danach verdeckt
from abc import ABC, abstractmethod

from register_app.domain.models import Beziehung, BeziehungsArt, FeldDefinition, Gruppe, Register, RegisterEntry


class RegisterRepository(ABC):
    """Ausgehender Port: Speicher für Register und ihre Einträge."""
    # Einträge
    @abstractmethod
    def list(self, subject_id: str | None = None) -> list[RegisterEntry]: ...

    @abstractmethod
    def get(self, entry_id: str) -> RegisterEntry | None: ...

    @abstractmethod
    def save(self, entry: RegisterEntry) -> None: ...

    @abstractmethod
    def delete(self, entry_id: str) -> None: ...

    # Register
    @abstractmethod
    def list_registers(self, subject_id: str | None = None) -> list[Register]: ...

    @abstractmethod
    def get_register(self, register_id: str) -> Register | None: ...

    @abstractmethod
    def save_register(self, register: Register) -> None: ...

    @abstractmethod
    def delete_register(self, register_id: str) -> None:
        """Löscht das Register samt seinen Einträgen."""

    @abstractmethod
    def delete_subject(self, subject_id: str) -> None: ...


class SteckbriefRepository(ABC):
    """Ausgehender Port: Felddefinitionen und Personengruppen der Steckbriefe (Werte liegen am Eintrag)."""
    @abstractmethod
    def list_felder(self, subject_id: str | None = None) -> list[FeldDefinition]: ...

    @abstractmethod
    def save_feld(self, feld: FeldDefinition) -> None: ...

    @abstractmethod
    def delete_feld(self, feld_id: str) -> None: ...

    @abstractmethod
    def list_gruppen(self, subject_id: str | None = None) -> list[Gruppe]: ...

    @abstractmethod
    def save_gruppe(self, gruppe: Gruppe) -> None: ...

    @abstractmethod
    def delete_gruppe(self, gruppe_id: str) -> None: ...

    @abstractmethod
    def delete_subject(self, subject_id: str) -> None: ...


class BeziehungenRepository(ABC):
    """Ausgehender Port: Beziehungsarten und Beziehungen zwischen Personen (BEZIEHUNGEN.md)."""
    @abstractmethod
    def list_arten(self, subject_id: str | None = None) -> list[BeziehungsArt]: ...

    @abstractmethod
    def save_art(self, art: BeziehungsArt) -> None: ...

    @abstractmethod
    def delete_art(self, art_id: str) -> None: ...

    @abstractmethod
    def list(self, subject_id: str | None = None) -> list[Beziehung]: ...

    @abstractmethod
    def save(self, beziehung: Beziehung) -> None: ...

    @abstractmethod
    def delete(self, beziehung_id: str) -> None: ...

    @abstractmethod
    def delete_subject(self, subject_id: str) -> None: ...


class EventPublisher(ABC):
    """Ausgehender Port: meldet Ereignisse an einen übergeordneten/externen Service."""
    @abstractmethod
    def publish(self, event: str, payload: dict) -> None: ...
