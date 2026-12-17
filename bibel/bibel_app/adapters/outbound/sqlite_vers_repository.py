"""Ausgehender Adapter: die eingelesenen Bibelverse in einer SQLite-Datei (`verse.db`, Standardbibliothek).

Warum nicht mehr nur `verse.json` im Speicher (JsonVersRepository): die ganze Bibel als Python-Objekte belegt
rund 40 MB Arbeitsspeicher, solange der Dienst läuft. Hier liest jede Anfrage nur, was sie braucht (ein Kapitel,
ein Vers, die Treffer einer Suche); der Speicher bleibt klein (Messung: docs im Proxmox-Repo, 171-bibelschule.md).

`verse.json` bleibt die Austauschdatei: `ersetze_alle` schreibt beide, und fehlt `verse.db` oder ist
`verse.json` neuer (z. B. nach einer Wiederherstellung), wird die Datenbank einmal daraus aufgebaut.
"""
import json
import sqlite3
import threading
from pathlib import Path

from bibel_app.adapters.outbound.json_repository import vers_als_dict, vers_aus_dict
from bibel_app.adapters.outbound.storage import atomic_write_text
from bibel_app.application.ports import VersRepository
from bibel_app.domain.models import Vers

_SPALTEN = "buch_index, kapitel, vers, text, id, ueberschrift, parallelstellen"


def _klein(text: str | None) -> str:
    # SQLites lower() kennt nur ASCII; die Suche soll auch „Ä“ und „ä“ gleich behandeln (wie str.lower()).
    return (text or "").lower()


class SqliteVersRepository(VersRepository):
    def __init__(self, json_pfad: Path, name: str = "Schlachter 2000 (aus der PDF gelesen)"):
        self.json_pfad = Path(json_pfad)
        self.pfad = self.json_pfad.with_suffix(".db")
        self.pruefliste_pfad = self.json_pfad.with_name("pruefliste.json")
        self.name = name
        self._lock = threading.Lock()
        self._geprueft = False

    def _verbinden(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.pfad, check_same_thread=False)
        con.create_function("klein", 1, _klein, deterministic=True)
        return con

    def _bereit(self) -> bool:
        """Baut verse.db aus verse.json, wenn nötig. Aufruf nur unter self._lock. False: es gibt keine Verse."""
        if self._geprueft:
            return self.pfad.exists()
        if self.json_pfad.exists() and (not self.pfad.exists()
                                        or self.json_pfad.stat().st_mtime > self.pfad.stat().st_mtime):
            self._schreiben([vers_aus_dict(v) for v in json.loads(self.json_pfad.read_text("utf-8"))])
        self._geprueft = True
        return self.pfad.exists()

    def _schreiben(self, verse: list[Vers]) -> None:
        neu = self.pfad.with_suffix(".db.neu")
        neu.unlink(missing_ok=True)
        con = sqlite3.connect(neu)
        try:
            # Kein Primärschlüssel auf (Buch, Kapitel, Vers): die Erkennung kann eine Nummer doppelt liefern (siehe
            # Prüfliste), verse.json behält dann beide – die Datenbank auch, in derselben Reihenfolge (rowid).
            con.execute("CREATE TABLE verse (buch_index INTEGER, kapitel INTEGER, vers INTEGER, text TEXT, id TEXT,"
                        " ueberschrift TEXT, parallelstellen TEXT)")
            con.execute("CREATE INDEX verse_stelle ON verse (buch_index, kapitel, vers)")
            con.executemany(f"INSERT INTO verse ({_SPALTEN}) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            [(v.buch_index, v.kapitel, v.vers, v.text, v.id, v.ueberschrift,
                              json.dumps(v.parallelstellen, ensure_ascii=False) if v.parallelstellen else None)
                             for v in verse])
            con.commit()
        finally:
            con.close()
        neu.replace(self.pfad)   # atomar: Leser sehen den alten oder den neuen Stand, nie einen halben

    @staticmethod
    def _vers(zeile) -> Vers:
        return Vers(buch_index=zeile[0], kapitel=zeile[1], vers=zeile[2], text=zeile[3], id=zeile[4] or "",
                    ueberschrift=zeile[5], parallelstellen=json.loads(zeile[6]) if zeile[6] else [])

    def _abfrage(self, sql: str, werte: tuple = ()) -> list[Vers]:
        with self._lock:
            if not self._bereit():
                return []
            con = self._verbinden()
            try:
                return [self._vers(z) for z in con.execute(f"SELECT {_SPALTEN} FROM verse {sql}", werte)]
            finally:
                con.close()

    def quelle_name(self) -> str:
        return self.name

    def ersetze_alle(self, verse: list[Vers]) -> None:
        with self._lock:
            atomic_write_text(self.json_pfad, json.dumps([vers_als_dict(v) for v in verse], ensure_ascii=False, indent=1))
            self._schreiben(verse)
            self._geprueft = True

    def speichere_pruefliste(self, eintraege: list[dict]) -> None:
        with self._lock:
            atomic_write_text(self.pruefliste_pfad, json.dumps(eintraege, ensure_ascii=False, indent=1))

    def pruefliste(self) -> list[dict]:
        with self._lock:
            if not self.pruefliste_pfad.exists():
                return []
            return json.loads(self.pruefliste_pfad.read_text("utf-8"))

    def kapitel(self, buch_index: int, kapitel: int) -> list[Vers]:
        return self._abfrage("WHERE buch_index = ? AND kapitel = ? ORDER BY vers, rowid", (buch_index, kapitel))

    def vers(self, buch_index: int, kapitel: int, vers: int) -> Vers | None:
        treffer = self._abfrage("WHERE buch_index = ? AND kapitel = ? AND vers = ? ORDER BY rowid", (buch_index, kapitel, vers))
        return treffer[0] if treffer else None

    def alle(self) -> list[Vers]:
        return self._abfrage("ORDER BY buch_index, kapitel, vers, rowid")

    def suche_verse(self, nadel: str) -> list[Vers]:
        return self._abfrage("WHERE instr(klein(text), ?) > 0 ORDER BY buch_index, kapitel, vers, rowid", (_klein(nadel),))

    def hat_verse(self) -> bool:
        with self._lock:
            if self.pfad.exists():
                return True
            return self.json_pfad.exists() and self.json_pfad.stat().st_size > 2
