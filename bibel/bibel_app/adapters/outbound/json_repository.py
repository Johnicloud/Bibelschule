"""Ausgehender Adapter: speichert die Buch-Seiten-Zuordnung (nicht die PDF-Datei selbst) in einer JSON-Datei."""
import json
import threading
from pathlib import Path

from bibel_app.adapters.outbound.storage import atomic_write_text, daily_backup
from bibel_app.application.ports import IndexRepository, VersRepository, VerweisRepository
from bibel_app.domain.models import Bibelindex, Buchseite, Vers, Verweis


class JsonIndexRepository(IndexRepository):
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def get(self) -> Bibelindex | None:
        with self._lock:
            if not self.path.exists():
                return None
            d = json.loads(self.path.read_text("utf-8"))
            return Bibelindex(
                dateiname=d.get("dateiname"),
                buchseiten=[Buchseite(buch_index=b["buch_index"], seite=b.get("seite"), erkannt=b.get("erkannt", False))
                            for b in d.get("buchseiten", [])])

    def save(self, index: Bibelindex) -> None:
        with self._lock:
            daily_backup(self.path)
            data = {"dateiname": index.dateiname,
                    "buchseiten": [{"buch_index": b.buch_index, "seite": b.seite, "erkannt": b.erkannt}
                                   for b in index.buchseiten]}
            atomic_write_text(self.path, json.dumps(data, ensure_ascii=False, indent=2))


def vers_aus_dict(v: dict) -> Vers:
    return Vers(buch_index=v["buch_index"], kapitel=v["kapitel"], vers=v["vers"], text=v["text"],
                id=v.get("id", ""), ueberschrift=v.get("ueberschrift"), parallelstellen=v.get("parallelstellen", []))


def vers_als_dict(v: Vers) -> dict:
    d = {"buch_index": v.buch_index, "kapitel": v.kapitel, "vers": v.vers, "text": v.text, "id": v.id}
    if v.ueberschrift:
        d["ueberschrift"] = v.ueberschrift
    if v.parallelstellen:
        d["parallelstellen"] = v.parallelstellen
    return d


class JsonVersRepository(VersRepository):
    """Eine Datei mit allen Versen (die ganze Bibel passt gut in eine JSON-Datei), dazu die Prüfliste des
    letzten Einlesens daneben (`pruefliste.json`). Tägliche Sicherung bewusst weggelassen wie beim Dateiinhalt
    selbst – ein erneutes Einlesen baut den Bestand ohnehin neu auf. Die Verse bleiben im Speicher, solange
    sich die Datei nicht ändert (vorher wurden je Aufruf 7,7 MB gelesen)."""
    def __init__(self, path: Path, name: str = "Schlachter 2000 (aus der PDF gelesen)"):
        self.path = Path(path)
        self.pruefliste_pfad = self.path.with_name("pruefliste.json")
        self.name = name
        self._lock = threading.Lock()
        self._stand: tuple[float, int] | None = None
        self._verse: list[Vers] = []
        self._kapitel: dict[tuple[int, int], list[Vers]] = {}

    def _laden(self) -> None:
        """Lädt neu, wenn sich die Datei geändert hat (Zeitstempel/Größe). Aufruf nur unter self._lock."""
        if not self.path.exists():
            self._stand, self._verse, self._kapitel = None, [], {}
            return
        st = self.path.stat()
        stand = (st.st_mtime, st.st_size)
        if stand == self._stand:
            return
        verse = sorted((vers_aus_dict(v) for v in json.loads(self.path.read_text("utf-8"))),
                       key=lambda v: (v.buch_index, v.kapitel, v.vers))
        kapitel: dict[tuple[int, int], list[Vers]] = {}
        for v in verse:
            kapitel.setdefault((v.buch_index, v.kapitel), []).append(v)
        self._stand, self._verse, self._kapitel = stand, verse, kapitel

    def quelle_name(self) -> str:
        return self.name

    def ersetze_alle(self, verse: list[Vers]) -> None:
        with self._lock:
            atomic_write_text(self.path, json.dumps([vers_als_dict(v) for v in verse], ensure_ascii=False, indent=1))
            self._stand = None

    def speichere_pruefliste(self, eintraege: list[dict]) -> None:
        with self._lock:
            atomic_write_text(self.pruefliste_pfad, json.dumps(eintraege, ensure_ascii=False, indent=1))

    def pruefliste(self) -> list[dict]:
        with self._lock:
            if not self.pruefliste_pfad.exists():
                return []
            return json.loads(self.pruefliste_pfad.read_text("utf-8"))

    def kapitel(self, buch_index: int, kapitel: int) -> list[Vers]:
        with self._lock:
            self._laden()
            return list(self._kapitel.get((buch_index, kapitel), []))

    def vers(self, buch_index: int, kapitel: int, vers: int) -> Vers | None:
        with self._lock:
            self._laden()
            return next((v for v in self._kapitel.get((buch_index, kapitel), []) if v.vers == vers), None)

    def alle(self) -> list[Vers]:
        with self._lock:
            self._laden()
            return list(self._verse)

    def hat_verse(self) -> bool:
        with self._lock:
            return self.path.exists() and self.path.stat().st_size > 2


class JsonVerweisRepository(VerweisRepository):
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _lesen(self) -> list[Verweis]:
        if not self.path.exists():
            return []
        d = json.loads(self.path.read_text("utf-8"))
        return [Verweis(id=v["id"], stelle=v["stelle"], art=v["art"], referenz=v["referenz"], titel=v.get("titel"))
                for v in d]

    def _schreiben(self, verweise: list[Verweis]) -> None:
        daily_backup(self.path)
        data = [{"id": v.id, "stelle": v.stelle, "art": v.art, "referenz": v.referenz, "titel": v.titel}
                for v in verweise]
        atomic_write_text(self.path, json.dumps(data, ensure_ascii=False, indent=2))

    def speichere(self, verweis: Verweis) -> None:
        with self._lock:
            verweise = [v for v in self._lesen() if v.id != verweis.id]
            verweise.append(verweis)
            self._schreiben(verweise)

    def zu_stelle(self, stelle: str) -> list[Verweis]:
        with self._lock:
            return [v for v in self._lesen() if v.stelle == stelle]

    def loesche(self, verweis_id: str) -> None:
        with self._lock:
            self._schreiben([v for v in self._lesen() if v.id != verweis_id])
