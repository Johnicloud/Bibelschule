"""Ausgehender Adapter: die Kommentar-Einträge in einer SQLite-Datei (`eintraege.db`, Standardbibliothek).

Warum nicht mehr `eintraege.json` (JsonEintraegeRepository): Matthew Henry allein sind rund 4100 Einträge und
32 MB Text. Die JSON-Fassung las bei JEDER Abfrage (ein Vers, ein Kapitel) die ganze Datei ein; das kostete
jedes Mal rund 140 MB Arbeitsspeicher, die der Prozess danach behielt. Hier liest eine Abfrage nur ihre Treffer.

Umzug: Gibt es noch keine `eintraege.db`, aber eine `eintraege.json`, wird sie beim ersten Zugriff übernommen
und danach in `eintraege.json.vor-sqlite` umbenannt (damit nie zwei Stände nebeneinander als gültig gelten).
Sicherung: vor dem ersten Schreiben eines Tages eine Kopie nach backups/ (wie storage.daily_backup).
"""
import json
import sqlite3
import threading
from pathlib import Path

from kommentare_app.adapters.outbound.storage import daily_backup
from kommentare_app.application.ports import EintraegeRepository
from kommentare_app.domain.models import KommentarEintrag

_SPALTEN = "id, quelle_id, buch_index, kapitel, vers_von, vers_bis, text, verweis_id"


def _zeile(e: KommentarEintrag) -> tuple:
    return (e.id, e.quelle_id, e.buch_index, e.kapitel, e.vers_von, e.vers_bis, e.text, e.verweis_id)


def _eintrag(z) -> KommentarEintrag:
    return KommentarEintrag(id=z[0], quelle_id=z[1], buch_index=z[2], kapitel=z[3], vers_von=z[4], vers_bis=z[5],
                            text=z[6], verweis_id=z[7])


class SqliteEintraegeRepository(EintraegeRepository):
    def __init__(self, json_pfad: Path):
        self.json_pfad = Path(json_pfad)
        self.pfad = self.json_pfad.with_suffix(".db")
        self._lock = threading.Lock()
        self._bereit = False

    @staticmethod
    def _tabelle(con: sqlite3.Connection) -> None:
        con.execute("CREATE TABLE IF NOT EXISTS eintraege (id TEXT PRIMARY KEY, quelle_id TEXT, buch_index INTEGER,"
                    " kapitel INTEGER, vers_von INTEGER, vers_bis INTEGER, text TEXT, verweis_id TEXT)")
        con.execute("CREATE INDEX IF NOT EXISTS eintraege_stelle ON eintraege (buch_index, kapitel)")
        con.execute("CREATE INDEX IF NOT EXISTS eintraege_quelle ON eintraege (quelle_id)")

    def _uebernehmen(self) -> None:
        """Baut eintraege.db aus eintraege.json in einer Nebendatei und benennt erst nach Erfolg um: bricht die
        Übernahme ab (Neustart, Fehler), gibt es weder eine halbe Datenbank noch fehlt die JSON-Datei."""
        neu = self.pfad.with_name(self.pfad.name + ".neu")
        neu.unlink(missing_ok=True)
        con = sqlite3.connect(neu)
        try:
            self._tabelle(con)
            alt = json.loads(self.json_pfad.read_text("utf-8"))
            con.executemany(f"INSERT OR REPLACE INTO eintraege ({_SPALTEN}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            [(d["id"], d["quelle_id"], d["buch_index"], d["kapitel"], d["vers_von"],
                              d["vers_bis"], d["text"], d.get("verweis_id")) for d in alt])
            del alt
            con.commit()
        finally:
            con.close()
        neu.replace(self.pfad)
        self.json_pfad.rename(self.json_pfad.with_name(self.json_pfad.name + ".vor-sqlite"))

    def _verbinden(self) -> sqlite3.Connection:
        """Aufruf nur unter self._lock. Übernimmt beim ersten Mal die alte JSON-Datei, legt sonst die Tabelle an."""
        if not self._bereit:
            if not self.pfad.exists() and self.json_pfad.exists():
                self._uebernehmen()
            self.pfad.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(self.pfad)
            self._tabelle(con)
            con.commit()
            self._bereit = True
            return con
        return sqlite3.connect(self.pfad)

    def _lesen(self, sql: str, werte: tuple = ()) -> list[KommentarEintrag]:
        with self._lock:
            con = self._verbinden()
            try:
                return [_eintrag(z) for z in con.execute(f"SELECT {_SPALTEN} FROM eintraege {sql}", werte)]
            finally:
                con.close()

    def _schreiben(self, aenderung) -> None:
        with self._lock:
            con = self._verbinden()
            con.close()
            daily_backup(self.pfad)    # Kopie, solange keine Verbindung offen ist
            con = self._verbinden()
            try:
                aenderung(con)
                con.commit()
            finally:
                con.close()

    def alle(self) -> list[KommentarEintrag]:
        return self._lesen("ORDER BY buch_index, kapitel, vers_von")

    def buecher_und_kapitel(self) -> dict[int, set[int]]:
        with self._lock:
            con = self._verbinden()
            try:
                ergebnis: dict[int, set[int]] = {}
                for buch, kapitel in con.execute("SELECT DISTINCT buch_index, kapitel FROM eintraege"):
                    ergebnis.setdefault(buch, set()).add(kapitel)
                return ergebnis
            finally:
                con.close()

    def zu_stelle(self, buch_index: int, kapitel: int, vers: int) -> list[KommentarEintrag]:
        return self._lesen("WHERE buch_index = ? AND kapitel = ? AND vers_von <= ? AND ? <= vers_bis ORDER BY vers_von",
                           (buch_index, kapitel, vers, vers))

    def zu_kapitel(self, buch_index: int, kapitel: int) -> list[KommentarEintrag]:
        return self._lesen("WHERE buch_index = ? AND kapitel = ? ORDER BY vers_von", (buch_index, kapitel))

    def zu_quelle(self, quelle_id: str) -> list[KommentarEintrag]:
        return self._lesen("WHERE quelle_id = ? ORDER BY buch_index, kapitel, vers_von", (quelle_id,))

    def get(self, eintrag_id: str) -> KommentarEintrag | None:
        treffer = self._lesen("WHERE id = ?", (eintrag_id,))
        return treffer[0] if treffer else None

    def save(self, eintrag: KommentarEintrag) -> None:
        self.save_alle([eintrag])

    def save_alle(self, eintraege: list[KommentarEintrag]) -> None:
        self._schreiben(lambda con: con.executemany(
            f"INSERT OR REPLACE INTO eintraege ({_SPALTEN}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [_zeile(e) for e in eintraege]))

    def delete(self, eintrag_id: str) -> None:
        self._schreiben(lambda con: con.execute("DELETE FROM eintraege WHERE id = ?", (eintrag_id,)))

    def delete_zu_quelle(self, quelle_id: str) -> list[KommentarEintrag]:
        betroffene = self.zu_quelle(quelle_id)
        self._schreiben(lambda con: con.execute("DELETE FROM eintraege WHERE quelle_id = ?", (quelle_id,)))
        return betroffene
