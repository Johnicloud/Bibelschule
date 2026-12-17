"""Ausgehender Adapter: speichert Einträge (register.json) und Register (registers.json) in JSON-Dateien."""
from __future__ import annotations  # Methoden heißen `list`; ohne das wäre `list[...]` danach verdeckt
import json
import threading
from pathlib import Path

from dataclasses import asdict

from register_app.application.ports import BeziehungenRepository, RegisterRepository, SteckbriefRepository
from register_app.adapters.outbound.storage import atomic_write_text, daily_backup
from register_app.domain.bible import BibleRef
from register_app.domain.models import Beziehung, BeziehungsArt, FeldDefinition, Gruppe, Register, RegisterEntry, Rolle


def _to_dict(e: RegisterEntry) -> dict:
    return {"id": e.id, "subject_id": e.subject_id, "register_id": e.register_id, "kind": e.legacy_kind,
            "name": e.name, "lat": e.lat, "lon": e.lon, "steckbrief": e.steckbrief, "gruppen": e.gruppen,
            "geschlecht": e.geschlecht,
            "refs": [{"book": r.book, "chapter": r.chapter, "verse": r.verse,
                      "chapter_end": r.chapter_end, "verse_end": r.verse_end} for r in e.refs]}


def _from_dict(d: dict) -> RegisterEntry:
    return RegisterEntry(
        id=d["id"], subject_id=d["subject_id"], register_id=d.get("register_id", ""),
        legacy_kind=d.get("kind", ""), name=d["name"], lat=d.get("lat", None), lon=d.get("lon", None),
        steckbrief=d.get("steckbrief") or {}, gruppen=d.get("gruppen") or [], geschlecht=d.get("geschlecht", ""),
        refs=[BibleRef(r["book"], r["chapter"], r["verse"], r["chapter_end"], r["verse_end"])
              for r in d.get("refs", [])])


class JsonRegisterRepository(RegisterRepository):
    def __init__(self, path: Path):
        self.path = Path(path)
        self.registers_path = self.path.with_name("registers.json")
        self._lock = threading.Lock()

    # Einträge
    def _read(self) -> dict[str, RegisterEntry]:
        if not self.path.exists():
            return {}
        return {d["id"]: _from_dict(d) for d in json.loads(self.path.read_text("utf-8"))}

    def _write(self, entries: dict[str, RegisterEntry]) -> None:
        daily_backup(self.path)
        atomic_write_text(self.path, json.dumps([_to_dict(e) for e in entries.values()], ensure_ascii=False, indent=2))

    # Register
    def _read_registers(self) -> dict[str, Register]:
        if not self.registers_path.exists():
            return {}
        return {d["id"]: Register(id=d["id"], subject_id=d["subject_id"], name=d["name"], art=d.get("art", ""))
                for d in json.loads(self.registers_path.read_text("utf-8"))}

    def _write_registers(self, registers: dict[str, Register]) -> None:
        daily_backup(self.registers_path)
        data = [{"id": r.id, "subject_id": r.subject_id, "name": r.name, "art": r.art} for r in registers.values()]
        atomic_write_text(self.registers_path, json.dumps(data, ensure_ascii=False, indent=2))

    def list(self, subject_id: str | None = None) -> list[RegisterEntry]:
        with self._lock:
            return [e for e in self._read().values() if subject_id is None or e.subject_id == subject_id]

    def get(self, entry_id: str) -> RegisterEntry | None:
        with self._lock:
            return self._read().get(entry_id)

    def save(self, entry: RegisterEntry) -> None:
        with self._lock:
            entries = self._read()
            entries[entry.id] = entry
            self._write(entries)

    def delete(self, entry_id: str) -> None:
        with self._lock:
            entries = self._read()
            entries.pop(entry_id, None)
            self._write(entries)

    def list_registers(self, subject_id: str | None = None) -> list[Register]:
        with self._lock:
            return [r for r in self._read_registers().values() if subject_id is None or r.subject_id == subject_id]

    def get_register(self, register_id: str) -> Register | None:
        with self._lock:
            return self._read_registers().get(register_id)

    def save_register(self, register: Register) -> None:
        with self._lock:
            registers = self._read_registers()
            registers[register.id] = register
            self._write_registers(registers)

    def delete_register(self, register_id: str) -> None:
        with self._lock:
            # erst die Einträge, dann das Register: bricht es dazwischen ab, bleibt nur ein leeres Register
            self._write({i: e for i, e in self._read().items() if e.register_id != register_id})
            registers = self._read_registers()
            registers.pop(register_id, None)
            self._write_registers(registers)

    def delete_subject(self, subject_id: str) -> None:
        with self._lock:
            self._write({i: e for i, e in self._read().items() if e.subject_id != subject_id})
            self._write_registers({i: r for i, r in self._read_registers().items() if r.subject_id != subject_id})


class JsonSteckbriefRepository(SteckbriefRepository):
    """Felddefinitionen und Gruppen in steckbrief.json neben register.json: {"felder": [...], "gruppen": [...]}."""
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _read(self) -> tuple[dict[str, FeldDefinition], dict[str, Gruppe]]:
        if not self.path.exists():
            return {}, {}
        d = json.loads(self.path.read_text("utf-8"))
        felder = {f["id"]: FeldDefinition(**f) for f in d.get("felder", [])}
        gruppen = {g["id"]: Gruppe(**g) for g in d.get("gruppen", [])}
        return felder, gruppen

    def _write(self, felder: dict[str, FeldDefinition], gruppen: dict[str, Gruppe]) -> None:
        daily_backup(self.path)
        data = {"felder": [asdict(f) for f in felder.values()], "gruppen": [asdict(g) for g in gruppen.values()]}
        atomic_write_text(self.path, json.dumps(data, ensure_ascii=False, indent=2))

    def list_felder(self, subject_id: str | None = None) -> list[FeldDefinition]:
        with self._lock:
            return [f for f in self._read()[0].values() if subject_id is None or f.subject_id == subject_id]

    def save_feld(self, feld: FeldDefinition) -> None:
        with self._lock:
            felder, gruppen = self._read()
            felder[feld.id] = feld
            self._write(felder, gruppen)

    def delete_feld(self, feld_id: str) -> None:
        with self._lock:
            felder, gruppen = self._read()
            felder.pop(feld_id, None)
            self._write(felder, gruppen)

    def list_gruppen(self, subject_id: str | None = None) -> list[Gruppe]:
        with self._lock:
            return [g for g in self._read()[1].values() if subject_id is None or g.subject_id == subject_id]

    def save_gruppe(self, gruppe: Gruppe) -> None:
        with self._lock:
            felder, gruppen = self._read()
            gruppen[gruppe.id] = gruppe
            self._write(felder, gruppen)

    def delete_gruppe(self, gruppe_id: str) -> None:
        with self._lock:
            felder, gruppen = self._read()
            gruppen.pop(gruppe_id, None)
            self._write(felder, gruppen)

    def delete_subject(self, subject_id: str) -> None:
        with self._lock:
            felder, gruppen = self._read()
            self._write({i: f for i, f in felder.items() if f.subject_id != subject_id},
                        {i: g for i, g in gruppen.items() if g.subject_id != subject_id})


def _art_from_dict(d: dict) -> BeziehungsArt:
    return BeziehungsArt(**{**d, "rolle_a": Rolle(**d["rolle_a"]), "rolle_b": Rolle(**d["rolle_b"])})


class JsonBeziehungenRepository(BeziehungenRepository):
    """Beziehungsarten und Beziehungen in beziehungen.json neben register.json: {"arten": [...], "beziehungen": [...]}."""
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _read(self) -> tuple[dict[str, BeziehungsArt], dict[str, Beziehung]]:
        if not self.path.exists():
            return {}, {}
        d = json.loads(self.path.read_text("utf-8"))
        arten = {a["id"]: _art_from_dict(a) for a in d.get("arten", [])}
        bez = {b["id"]: Beziehung(**b) for b in d.get("beziehungen", [])}
        return arten, bez

    def _write(self, arten: dict[str, BeziehungsArt], bez: dict[str, Beziehung]) -> None:
        daily_backup(self.path)
        data = {"arten": [asdict(a) for a in arten.values()], "beziehungen": [asdict(b) for b in bez.values()]}
        atomic_write_text(self.path, json.dumps(data, ensure_ascii=False, indent=2))

    def list_arten(self, subject_id: str | None = None) -> list[BeziehungsArt]:
        with self._lock:
            return [a for a in self._read()[0].values() if subject_id is None or a.subject_id == subject_id]

    def save_art(self, art: BeziehungsArt) -> None:
        with self._lock:
            arten, bez = self._read()
            arten[art.id] = art
            self._write(arten, bez)

    def delete_art(self, art_id: str) -> None:
        with self._lock:
            arten, bez = self._read()
            arten.pop(art_id, None)
            self._write(arten, bez)

    def list(self, subject_id: str | None = None) -> list[Beziehung]:
        with self._lock:
            return [b for b in self._read()[1].values() if subject_id is None or b.subject_id == subject_id]

    def save(self, beziehung: Beziehung) -> None:
        with self._lock:
            arten, bez = self._read()
            bez[beziehung.id] = beziehung
            self._write(arten, bez)

    def delete(self, beziehung_id: str) -> None:
        with self._lock:
            arten, bez = self._read()
            bez.pop(beziehung_id, None)
            self._write(arten, bez)

    def delete_subject(self, subject_id: str) -> None:
        with self._lock:
            arten, bez = self._read()
            self._write({i: a for i, a in arten.items() if a.subject_id != subject_id},
                        {i: b for i, b in bez.items() if b.subject_id != subject_id})
