"""Ausgehender Adapter: Bibeltext aus einer fertigen Textdatei statt aus der PDF – die zweite Umsetzung des
Ports `BibeltextQuelle` (z. B. für eine andere Übersetzung oder eine geprüfte Ausgabe). Auswahl in main.py:
BIBELTEXT_QUELLE=textdatei, BIBELTEXT_DATEI=/data/bibeltext.tsv, BIBELTEXT_NAME="Luther 1912".

Format: eine Zeile je Vers, Tabulator-getrennt: Buch, Kapitel, Vers, Text (Buch als Kürzel oder Name, wie
`find_book` es versteht, z. B. „1Mo“ oder „Johannes“). Leere Zeilen und Zeilen mit „#“ am Anfang zählen nicht.
Unbekannte Bücher oder kaputte Zeilen landen auf der Prüfliste, statt das Laden abzubrechen."""
import threading
from pathlib import Path

from bibel_app.application.ports import BibeltextQuelle
from bibel_app.domain.bible import Stelle, find_book
from bibel_app.domain.models import Vers


class TextdateiBibeltextQuelle(BibeltextQuelle):
    def __init__(self, path: Path, name: str = "Textdatei"):
        self.path = Path(path)
        self.name = name
        self._lock = threading.Lock()
        self._stand = None
        self._verse: list[Vers] = []
        self._kapitel: dict[tuple[int, int], list[Vers]] = {}
        self._pruefliste: list[dict] = []

    def _laden(self) -> None:
        if not self.path.exists():
            self._verse, self._kapitel = [], {}
            self._pruefliste = [{"stelle": None, "art": "quelle", "text": f"Datei {self.path} fehlt."}]
            return
        st = self.path.stat()
        if (st.st_mtime, st.st_size) == self._stand:
            return
        verse, pruef = [], []
        for nr, zeile in enumerate(self.path.read_text("utf-8").splitlines(), 1):
            if not zeile.strip() or zeile.startswith("#"):
                continue
            teile = zeile.split("\t", 3)
            buch = find_book(teile[0]) if len(teile) == 4 else None
            if buch is None or not teile[1].strip().isdigit() or not teile[2].strip().isdigit():
                pruef.append({"stelle": None, "art": "zeile", "text": f"Zeile {nr} nicht lesbar: {zeile[:60]}"})
                continue
            k, v = int(teile[1]), int(teile[2])
            verse.append(Vers(buch_index=buch.index, kapitel=k, vers=v, text=teile[3].strip(),
                              id=Stelle(buch.index, k, v).format()))
        verse.sort(key=lambda v: (v.buch_index, v.kapitel, v.vers))
        kapitel: dict[tuple[int, int], list[Vers]] = {}
        for v in verse:
            kapitel.setdefault((v.buch_index, v.kapitel), []).append(v)
        self._stand, self._verse, self._kapitel, self._pruefliste = (st.st_mtime, st.st_size), verse, kapitel, pruef

    def quelle_name(self) -> str:
        return self.name

    def kapitel(self, buch_index: int, kapitel: int) -> list[Vers]:
        with self._lock:
            self._laden()
            return list(self._kapitel.get((buch_index, kapitel), []))

    def vers(self, buch_index: int, kapitel: int, vers: int) -> Vers | None:
        return next((v for v in self.kapitel(buch_index, kapitel) if v.vers == vers), None)

    def alle(self) -> list[Vers]:
        with self._lock:
            self._laden()
            return list(self._verse)

    def hat_verse(self) -> bool:
        return bool(self.alle())

    def pruefliste(self) -> list[dict]:
        with self._lock:
            self._laden()
            return list(self._pruefliste)
