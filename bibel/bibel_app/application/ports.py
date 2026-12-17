"""Ports: so sieht die Anwendung ihre Umwelt."""
from __future__ import annotations

from abc import ABC, abstractmethod

from bibel_app.domain.models import Bibelindex, Vers, Verweis


class IndexRepository(ABC):
    """Ausgehender Port: die Buch-Seiten-Zuordnung (nicht die PDF-Datei selbst)."""
    @abstractmethod
    def get(self) -> Bibelindex | None: ...

    @abstractmethod
    def save(self, index: Bibelindex) -> None: ...


class BibeltextQuelle(ABC):
    """Ausgehender Port: WOHER der Bibeltext kommt. Alles, was in der App Bibeltext zeigt oder durchsucht
    (Nachschlagen, Kapitel, Wort, Konkordanz; über die API auch schnelllesen, fragenki und die Oberfläche),
    liest nur über diesen Port. Heute: die aus der Schlachter-PDF gelesenen Verse (`JsonVersRepository`);
    austauschbar z. B. gegen eine fertige Textdatei (`TextdateiBibeltextQuelle`), Auswahl in main.py über
    BIBELTEXT_QUELLE – ohne dass ein Aufrufer etwas merkt."""
    @abstractmethod
    def quelle_name(self) -> str: ...

    @abstractmethod
    def kapitel(self, buch_index: int, kapitel: int) -> list[Vers]: ...

    @abstractmethod
    def vers(self, buch_index: int, kapitel: int, vers: int) -> Vers | None: ...

    @abstractmethod
    def alle(self) -> list[Vers]:
        """Alle Verse, sortiert nach Buch/Kapitel/Vers – Grundlage für die Konkordanz-Suche."""

    @abstractmethod
    def hat_verse(self) -> bool: ...

    def suche_verse(self, nadel: str) -> list[Vers]:
        """Verse, deren Text `nadel` enthält (Groß/Klein egal), sortiert wie `alle()`. Eine Quelle, die das selbst
        kann (z. B. eine Datenbank), überschreibt das, damit nicht jede Suche die ganze Bibel in den Speicher holt."""
        nadel = nadel.lower()
        return [v for v in self.alle() if nadel in v.text.lower()]

    def pruefliste(self) -> list[dict]:
        """Stellen, die beim Einlesen nicht eindeutig waren (leer, wenn die Quelle geprüft ist)."""
        return []


class VersRepository(BibeltextQuelle):
    """Ausgehender Port: die aus der PDF herausgelesenen Bibelverse (speicherbar) – zugleich eine Bibeltext-
    Quelle."""
    @abstractmethod
    def ersetze_alle(self, verse: list[Vers]) -> None: ...

    def speichere_pruefliste(self, eintraege: list[dict]) -> None:
        """Prüfliste des letzten Einlesens (siehe BibelService.verse_im_hintergrund_einlesen)."""

    def quelle_name(self) -> str:
        return "PDF"


class VerweisRepository(ABC):
    """Ausgehender Port: Verweise von irgendwo in der App auf eine Bibelstelle (siehe domain/models.py)."""
    @abstractmethod
    def speichere(self, verweis: Verweis) -> None: ...

    @abstractmethod
    def zu_stelle(self, stelle: str) -> list[Verweis]: ...

    @abstractmethod
    def loesche(self, verweis_id: str) -> None: ...


class DateiSpeicher(ABC):
    """Ausgehender Port: der Inhalt der einen hinterlegten Bibel-PDF-Datei."""
    @abstractmethod
    def speichere(self, inhalt: bytes) -> None: ...

    @abstractmethod
    def lies(self) -> bytes | None: ...


class PdfText(ABC):
    """Ausgehender Port: liest eine PDF-Datei und versucht, die Startseite jedes Bibelbuchs zu erkennen."""
    @abstractmethod
    def buchseiten_erkennen(self, pdf: bytes) -> dict[int, int]:
        """{buch_index: pdf_seite (1-basiert)} für die Bücher, die erkannt wurden. Fehlende Bücher trägt
        man von Hand nach (siehe Entscheidungen: automatische Erkennung ist ein Vorschlag, kein Zwang)."""


class VerseExtractor(ABC):
    """Ausgehender Port: liest den eigentlichen Verstext eines Buches aus der PDF (siehe verse_extractor.py)."""
    @abstractmethod
    def buch_verse(self, pdf: bytes, von_seite: int, bis_seite: int | None) -> list[tuple[int, int, str]]:
        """[(kapitel, vers, text), ...] für ein Buch, zwischen `von_seite` und `bis_seite` (1-basiert, inklusive,
        None = bis zum Ende der Datei)."""

    def buch_lesen(self, pdf: bytes, von_seite: int, bis_seite: int | None):
        """Wie `buch_verse`, dazu Abschnitte (Überschrift, Parallelstellen je Vers) und Hinweise für die
        Prüfliste. Ergebnis mit den Feldern `verse`, `abschnitte`, `hinweise`. Standard: nur die Verse."""
        from types import SimpleNamespace
        return SimpleNamespace(verse=self.buch_verse(pdf, von_seite, bis_seite), abschnitte={}, hinweise=[])


class Texterkennung(ABC):
    """Ausgehender Port: macht eine gescannte Bibel-PDF ohne eigene Textebene (z. B. ein altes, in Fraktur
    gesetztes Faksimile) erst einmal lesbar, bevor Seiten-/Verserkennung überhaupt ansetzen können."""
    @abstractmethod
    def noetig(self, pdf: bytes) -> bool:
        """True, wenn die Datei praktisch keinen eigenen Text hat (gescannt) und zuerst per Texterkennung
        erschlossen werden muss."""

    @abstractmethod
    def erkennen(self, pdf: bytes) -> bytes:
        """Dieselbe Datei mit einer unsichtbaren Textebene über den Seitenbildern (Aussehen bleibt gleich).
        Wirft InvalidInput bei Fehlern."""
