"""Anwendungsfälle. Kennen nur Domäne und Ports."""
import logging
from collections import Counter

from register_app.application.ports import EventPublisher, RegisterRepository
from register_app.domain.bible import BibleRef, name_sort_key, parse_ref, split_refs
from register_app.domain.errors import InvalidInput, NotFound
from register_app.domain.models import ARTEN, Register, RegisterEntry

log = logging.getLogger(__name__)

SORTS = ("name", "bibel")
LEGACY_REGISTERS = {"person": "Namen", "place": "Orte"}   # so hießen die zwei festen Register früher


def _clean(text: str, what: str) -> str:
    text = (text or "").strip()
    if not text:
        raise InvalidInput(f"{what} darf nicht leer sein.")
    return text


def _check_coords(lat: float | None, lon: float | None) -> None:
    if (lat is None) != (lon is None):
        raise InvalidInput("Breite und Länge nur zusammen angeben.")
    if lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise InvalidInput("Koordinaten sind außerhalb des gültigen Bereichs.")


def guess_art(name: str) -> str:
    """Art eines Registers aus seinem Namen: „Namen“/„Personen“ -> personen, „Orte“/„Städte“ -> orte."""
    n = name_sort_key(name)
    if n in ("namen", "name") or "person" in n:
        return "personen"
    if n.startswith("ort") or any(w in n for w in ("staedte", "stadte", "laender", "lander", "landschaft")):
        return "orte"
    return "allgemein"


def _check_art(art: str) -> str:
    if art not in ARTEN:
        raise InvalidInput("Die Art eines Registers ist personen, orte oder allgemein.")
    return art


class RegisterService:
    def __init__(self, repo: RegisterRepository, events: EventPublisher | None = None):
        self.repo = repo
        self.events = events

    def _emit(self, event: str, payload: dict) -> None:
        if self.events:
            self.events.publish(event, payload)

    def _register(self, register_id: str) -> Register:
        register = self.repo.get_register(register_id)
        if register is None:
            raise NotFound("Register nicht gefunden.")
        return register

    def _check_unique(self, subject_id: str, name: str, own_id: str | None = None) -> None:
        if any(r.name.casefold() == name.casefold() and r.id != own_id for r in self.repo.list_registers(subject_id)):
            raise InvalidInput("Dieses Register gibt es in diesem Fach schon.")

    # Register
    def list_registers(self, subject_id: str) -> list[tuple[Register, int]]:
        """Alle Register eines Fachs in der Reihenfolge, in der sie angelegt wurden, mit Zahl der Einträge."""
        counts = Counter(e.register_id for e in self.repo.list(subject_id))
        return [(r, counts[r.id]) for r in self.repo.list_registers(subject_id)]

    def create_register(self, subject_id: str, name: str, art: str | None = None) -> Register:
        subject_id, name = _clean(subject_id, "Das Fach"), _clean(name, "Der Name des Registers")
        self._check_unique(subject_id, name)
        register = Register(subject_id=subject_id, name=name, art=_check_art(art) if art else guess_art(name))
        self.repo.save_register(register)
        self._emit("register.created", {"subject_id": subject_id, "register_id": register.id, "name": name})
        return register

    def rename_register(self, register_id: str, name: str, art: str | None = None) -> Register:
        """Umbenennen und/oder Art ändern. Werte (Koordinaten, Steckbriefe) bleiben beim Wechsel der Art
        gespeichert und sind wieder da, wenn die Art zurückgestellt wird."""
        register = self._register(register_id)
        name = _clean(name, "Der Name des Registers")
        self._check_unique(register.subject_id, name, register.id)
        register.name = name
        if art:
            register.art = _check_art(art)
        self.repo.save_register(register)
        return register

    def delete_register(self, register_id: str) -> None:
        register = self._register(register_id)
        self.repo.delete_register(register.id)
        self._emit("register.deleted", {"subject_id": register.subject_id, "register_id": register.id})

    def register_names(self) -> dict[str, str]:
        return {r.id: r.name for r in self.repo.list_registers()}

    # Einträge
    def add_entry(self, register_id: str, name: str, refs: list[str],
                  lat: float | None = None, lon: float | None = None) -> RegisterEntry:
        """Legt einen Eintrag an. Gibt es ihn im Register schon, kommen die Stellen dazu.
        Koordinaten sind optional (von Hand eingetragen); ohne Angabe bleiben vorhandene unangetastet."""
        register = self._register(register_id)
        name = _clean(name, "Der Name")
        _check_coords(lat, lon)
        if lat is not None and register.art != "orte":
            raise InvalidInput("Koordinaten gibt es nur im Ortsregister.")
        parts = split_refs(refs)
        if not parts:
            raise InvalidInput("Gib mindestens eine Bibelstelle an.")
        parsed = [parse_ref(p) for p in parts]          # eine falsche Stelle bricht alles ab, nichts wird halb gespeichert

        probe = RegisterEntry(subject_id=register.subject_id, register_id=register.id, name=name)
        entry = next((e for e in self.repo.list(register.subject_id)
                      if e.register_id == register.id and e.name_key == probe.name_key), None)
        created = entry is None
        entry = entry or probe
        entry.add_refs(parsed)
        if lat is not None or lon is not None:
            entry.lat, entry.lon = lat, lon
        self.repo.save(entry)
        self._emit("register.entry_added" if created else "register.entry_updated",
                   {"subject_id": register.subject_id, "register_id": register.id,
                    "entry_id": entry.id, "name": entry.name})
        return entry

    def set_location(self, entry_id: str, lat: float | None, lon: float | None) -> RegisterEntry:
        """Setzt oder löscht die Koordinaten eines Eintrags, ohne Name/Stellen anzutasten."""
        entry = self.repo.get(entry_id)
        if entry is None:
            raise NotFound("Eintrag nicht gefunden.")
        _check_coords(lat, lon)
        register = self.repo.get_register(entry.register_id)
        if lat is not None and (register is None or register.art != "orte"):
            raise InvalidInput("Koordinaten gibt es nur im Ortsregister.")
        entry.lat, entry.lon = lat, lon
        self.repo.save(entry)
        return entry

    def list_entries(self, subject_id: str | None = None, register_id: str | None = None,
                     sort: str = "name") -> list[RegisterEntry]:
        if sort not in SORTS:
            raise InvalidInput("Sortiert wird nach name oder bibel.")
        if register_id:
            register = self._register(register_id)
            entries = [e for e in self.repo.list(register.subject_id) if e.register_id == register.id]
        else:
            entries = self.repo.list(subject_id)
        if sort == "bibel":
            return sorted(entries, key=lambda e: (e.refs[0].sort_key if e.refs else (999,), e.name_key))
        return sorted(entries, key=lambda e: (e.name_key, e.name))

    def update_entry(self, entry_id: str, name: str, refs: list[str]) -> RegisterEntry:
        """Ändert Name und Bibelstellen eines Eintrags (ersetzt beides, anders als `add_entry`, das Stellen
        nur ergänzt). Name muss im Register weiterhin eindeutig sein (der Eintrag selbst zählt nicht mit)."""
        entry = self.repo.get(entry_id)
        if entry is None:
            raise NotFound("Eintrag nicht gefunden.")
        name = _clean(name, "Der Name")
        parts = split_refs(refs)
        if not parts:
            raise InvalidInput("Gib mindestens eine Bibelstelle an.")
        parsed = sorted({parse_ref(p) for p in parts}, key=lambda r: r.sort_key)

        name_key_neu = RegisterEntry(subject_id=entry.subject_id, register_id=entry.register_id,
                                      name=name).name_key
        doppelt = any(e.id != entry.id and e.register_id == entry.register_id and e.name_key == name_key_neu
                      for e in self.repo.list(entry.subject_id))
        if doppelt:
            raise InvalidInput(f"„{name}“ gibt es in diesem Register schon.")

        entry.name = name
        entry.refs = parsed
        self.repo.save(entry)
        self._emit("register.entry_updated", {"subject_id": entry.subject_id, "register_id": entry.register_id,
                                                "entry_id": entry.id, "name": entry.name})
        return entry

    def delete_entry(self, entry_id: str) -> RegisterEntry:
        entry = self.repo.get(entry_id)
        if entry is None:
            raise NotFound("Eintrag nicht gefunden.")
        self.repo.delete(entry_id)
        self._emit("register.entry_deleted", {"subject_id": entry.subject_id, "entry_id": entry.id})
        return entry

    def by_passage(self, subject_id: str | None = None,
                   register_id: str | None = None) -> list[tuple[BibleRef, list[RegisterEntry]]]:
        """Bibelstellenregister: zu jeder Stelle (in Bibelreihenfolge) die Einträge, die dort vorkommen."""
        grouped: dict[BibleRef, list[RegisterEntry]] = {}
        for entry in self.list_entries(subject_id, register_id):
            for ref in entry.refs:
                grouped.setdefault(ref, []).append(entry)
        return sorted(grouped.items(), key=lambda kv: kv[0].sort_key)

    # Übernahme alter Daten
    def migrate_legacy(self) -> int:
        """Früher gab es nur Namen und Orte. Solche Einträge wandern in die Register „Namen“ und „Orte“
        ihres Fachs. Gefahrlos mehrfach aufrufbar. Gibt die Zahl der übernommenen Einträge zurück."""
        moved = 0
        for entry in [e for e in self.repo.list() if not e.register_id]:
            name = LEGACY_REGISTERS.get(entry.legacy_kind, "Namen")
            register = next((r for r in self.repo.list_registers(entry.subject_id)
                             if r.name.casefold() == name.casefold()), None)
            if register is None:
                register = Register(subject_id=entry.subject_id, name=name)
                self.repo.save_register(register)
            entry.register_id = register.id
            self.repo.save(entry)
            moved += 1
        return moved

    def migrate_art(self) -> dict:
        """Register ohne Art bekommen sie aus dem Namen (gefahrlos mehrfach). Zählt Einträge mit Koordinaten
        außerhalb von Ortsregistern: die bleiben gespeichert, werden aber nicht mehr angezeigt."""
        gesetzt = 0
        for register in self.repo.list_registers():
            if not register.art:
                register.art = guess_art(register.name)
                self.repo.save_register(register)
                gesetzt += 1
        arten = {r.id: r.art for r in self.repo.list_registers()}
        fremd = [e for e in self.repo.list() if e.lat is not None and arten.get(e.register_id) != "orte"]
        for e in fremd:
            log.warning("Koordinaten außerhalb eines Ortsregisters (bleiben gespeichert): %s (%s)", e.name, e.id)
        return {"art_gesetzt": gesetzt, "koordinaten_ausserhalb_orte": len(fremd)}

    # Fach-Hooks
    def discard_subject(self, subject_id: str) -> None:
        self.repo.delete_subject(subject_id)

    def subject_status(self, subject_id: str) -> dict:
        entries = self.repo.list(subject_id)
        return {"registers": len(self.repo.list_registers(subject_id)), "entries": len(entries),
                "refs": sum(len(e.refs) for e in entries)}
