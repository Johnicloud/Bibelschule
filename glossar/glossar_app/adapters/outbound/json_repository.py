"""Ausgehender Adapter: speichert alles in einer JSON-Datei (atomar, mit täglicher Sicherung).

Wichtig für die Daten: neue Felder immer mit .get(..., Standardwert) lesen, alte Felder nie umbenennen oder
löschen, ohne die Datei zu migrieren. So bleiben vorhandene Daten beim Erweitern des Dienstes erhalten."""
from __future__ import annotations  # `list` als Methodenname verdeckt sonst den Typ in Annotationen (Python < 3.14)

import json
import threading
from pathlib import Path

from glossar_app.adapters.outbound.storage import atomic_write_text, daily_backup
from glossar_app.application.ports import GlossarRepository, KategorienRepository
from glossar_app.domain.kategorien import BEGRIFF, Kategorie
from glossar_app.domain.models import GlossarEintrag, RegisterVerweis, Stellenverweis, new_id


def _to_dict(e: GlossarEintrag) -> dict:
    return {"id": e.id, "wort": e.wort, "transliteration": e.transliteration, "erklaerung": e.erklaerung,
            "stellen": [{"stelle": s.stelle, "verweis_id": s.verweis_id} for s in e.stellen],
            "register_verweise": [{"id": r.id, "subject_id": r.subject_id, "register_id": r.register_id,
                                    "eintrag_id": r.eintrag_id} for r in e.register_verweise],
            "kategorie": e.kategorie}


def _from_dict(d: dict) -> GlossarEintrag:
    return GlossarEintrag(
        id=d["id"], wort=d["wort"], transliteration=d.get("transliteration", ""), erklaerung=d.get("erklaerung", ""),
        stellen=[Stellenverweis(s["stelle"], s.get("verweis_id")) for s in d.get("stellen", [])],
        register_verweise=[RegisterVerweis(r["subject_id"], r["register_id"], r["eintrag_id"], r.get("id") or new_id())
                            for r in d.get("register_verweise", [])],
        kategorie=d.get("kategorie") or BEGRIFF)


class JsonGlossarRepository(GlossarRepository):
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _read(self) -> dict[str, GlossarEintrag]:
        if not self.path.exists():
            return {}
        return {d["id"]: _from_dict(d) for d in json.loads(self.path.read_text("utf-8"))}

    def _write(self, eintraege: dict[str, GlossarEintrag]) -> None:
        daily_backup(self.path)
        atomic_write_text(self.path, json.dumps([_to_dict(e) for e in eintraege.values()], ensure_ascii=False, indent=2))

    def list(self) -> list[GlossarEintrag]:
        with self._lock:
            return list(self._read().values())

    def get(self, eintrag_id: str) -> GlossarEintrag | None:
        with self._lock:
            return self._read().get(eintrag_id)

    def save(self, eintrag: GlossarEintrag) -> None:
        with self._lock:
            eintraege = self._read()
            eintraege[eintrag.id] = eintrag
            self._write(eintraege)

    def delete(self, eintrag_id: str) -> None:
        with self._lock:
            eintraege = self._read()
            eintraege.pop(eintrag_id, None)
            self._write(eintraege)


class JsonKategorienRepository(KategorienRepository):
    """Eigene Kategorien in einer eigenen Datei neben den Einträgen (kategorien.json)."""
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def list(self) -> list[Kategorie]:
        with self._lock:
            if not self.path.exists():
                return []
            return [Kategorie(d["schluessel"], d["name"], d.get("mehrzahl") or d["name"], True)
                    for d in json.loads(self.path.read_text("utf-8"))]

    def save_all(self, kategorien: list[Kategorie]) -> None:
        with self._lock:
            daily_backup(self.path)
            atomic_write_text(self.path, json.dumps([{"schluessel": k.schluessel, "name": k.name, "mehrzahl": k.mehrzahl}
                                                     for k in kategorien], ensure_ascii=False, indent=2))
