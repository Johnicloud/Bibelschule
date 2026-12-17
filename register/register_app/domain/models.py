"""Domäne: Register eines Fachs mit Einträgen und ihren Bibelstellen. Reine Python-Objekte."""
from dataclasses import dataclass, field
from uuid import uuid4

from register_app.domain.bible import BibleRef, name_sort_key


def new_id() -> str:
    return uuid4().hex


@dataclass
class Register:
    """Ein Register eines Fachs, z. B. „Namen“, „Orte“ oder „Völker“. Pro Fach beliebig viele."""
    subject_id: str
    name: str
    id: str = field(default_factory=new_id)
    art: str = ""   # "personen" | "orte" | "allgemein"; leer = noch nicht bestimmt (siehe migrate_art)


@dataclass
class RegisterEntry:
    """Ein Eintrag eines Registers mit allen Bibelstellen, in denen er vorkommt."""
    subject_id: str
    register_id: str
    name: str
    refs: list[BibleRef] = field(default_factory=list)
    id: str = field(default_factory=new_id)
    legacy_kind: str = ""   # alte Daten: "person" oder "place"; nur noch für die Übernahme in Register (JSON-Feld "kind")
    lat: float | None = None   # Koordinaten, von Hand eingetragen (keine Geocoding-API); setzen nur noch in
    lon: float | None = None   # Ortsregistern, alte Werte anderswo bleiben gespeichert (siehe STECKBRIEF.md)
    steckbrief: dict = field(default_factory=dict)    # feld_id -> Wert (nur Personenregister)
    gruppen: list[str] = field(default_factory=list)  # IDs der Personengruppen
    geschlecht: str = ""   # "m" | "w" | "" (unbekannt); nur für die Beschriftung von Beziehungen (Ehemann/Ehefrau)

    @property
    def name_key(self) -> str:
        return name_sort_key(self.name)

    def add_refs(self, refs: list[BibleRef]) -> int:
        """Fügt neue Stellen hinzu (ohne Doppelte), hält sie in Bibelreihenfolge. Gibt die Zahl neuer Stellen zurück."""
        new = [r for r in dict.fromkeys(refs) if r not in self.refs]
        self.refs = sorted(self.refs + new, key=lambda r: r.sort_key)
        return len(new)


ARTEN = ("personen", "orte", "allgemein")
FELDTYPEN = ("text", "langtext", "zahl", "datum", "auswahl", "person", "ort", "bibelstelle", "beziehungen", "ereignisse")
GELTUNGEN = ("alle", "gruppe", "person")


@dataclass
class Gruppe:
    """Selbst angelegte Gruppe eines Fachs, z. B. „Könige“ (Personen) oder „Städte in Galiläa“ (Orte)."""
    subject_id: str
    name: str
    id: str = field(default_factory=new_id)
    bereich: str = "personen"   # "personen" oder "orte"


@dataclass
class FeldDefinition:
    """Ein Feld des Steckbriefs bzw. der Ortsbeschreibung. Gilt für alle Personen/Orte des Fachs, eine Gruppe oder einen Eintrag."""
    subject_id: str
    name: str
    typ: str
    geltung: str = "alle"
    gruppe_id: str = ""
    eintrag_id: str = ""
    optionen: list[str] = field(default_factory=list)
    mehrfach: bool = False
    position: int = 0
    ausgeblendet: bool = False
    standard: str = ""
    id: str = field(default_factory=new_id)
    bereich: str = "personen"   # Steckbrief (personen) oder Ortsbeschreibung (orte)

    def gilt_fuer(self, entry: "RegisterEntry") -> bool:
        if self.geltung == "alle":
            return True
        if self.geltung == "gruppe":
            return self.gruppe_id in entry.gruppen
        return self.eintrag_id == entry.id


GESCHLECHTER = ("m", "w", "")


@dataclass
class Rolle:
    """Bezeichnung einer Seite einer Beziehung, z. B. Vater/Mutter/Elternteil, Mehrzahl „Eltern“."""
    m: str
    w: str
    n: str          # ohne bekanntes Geschlecht
    mehrzahl: str

    def fuer(self, geschlecht: str) -> str:
        return {"m": self.m, "w": self.w}.get(geschlecht) or self.n


@dataclass
class BeziehungsArt:
    """Art einer Beziehung zwischen zwei Personen. Seite a und b, z. B. a = Vater/Mutter, b = Sohn/Tochter.
    Gegenseitig (Ehe, Geschwister): beide Seiten heißen gleich, die Reihenfolge a/b ist ohne Bedeutung."""
    subject_id: str
    name: str
    rolle_a: Rolle
    rolle_b: Rolle
    gegenseitig: bool = False
    standard: str = ""      # Schlüssel der vorgegebenen Arten, sonst leer
    position: int = 0
    id: str = field(default_factory=new_id)


@dataclass
class Beziehung:
    """Eine Verknüpfung zwischen zwei Personen. Nur einmal gespeichert, beide Personen sehen sie
    (die Gegenrichtung ergibt sich aus der Art)."""
    subject_id: str
    art_id: str
    a_id: str
    b_id: str
    stellen: list[str] = field(default_factory=list)   # normalisiert, z. B. „1Mo 20,12“
    notiz: str = ""
    id: str = field(default_factory=new_id)

    def andere(self, person_id: str) -> tuple[str, str]:
        """(ID der anderen Person, ihre Seite a/b) aus Sicht von person_id."""
        return (self.b_id, "b") if self.a_id == person_id else (self.a_id, "a")
