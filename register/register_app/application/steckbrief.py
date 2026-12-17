"""Anwendungsfälle Steckbrief (Personenregister) und Vorschlag für das Lexikon. Modell: STECKBRIEF.md."""
import threading
from datetime import date

from register_app.application.ports import RegisterRepository, SteckbriefRepository
from register_app.domain.bible import parse_ref, split_refs
from register_app.domain.errors import InvalidInput, NotFound
from register_app.domain.models import FELDTYPEN, GELTUNGEN, FeldDefinition, Gruppe, Register, RegisterEntry

# (Schlüssel, Name, Typ): werden je Fach beim ersten Aufruf angelegt, danach wie eigene Felder behandelt.
STANDARDFELDER = {
    "personen": [
        ("bedeutung", "Bedeutung des Namens", "text", False),
        ("lebenszeit", "Lebenszeit / Epoche", "text", False),
        ("herkunft", "Herkunft", "ort", False),
        ("rolle", "Rolle / Amt", "text", False),
        ("ereignisse", "Wichtige Ereignisse", "ereignisse", False),
        ("notizen", "Notizen", "langtext", False),
    ],
    "orte": [   # Ortsbeschreibung; die Koordinaten stehen am Eintrag selbst
        ("beschreibung", "Beschreibung", "langtext", False),
        ("heute", "Heutiger Name / Lage", "text", False),
        ("bedeutung", "Bedeutung", "text", False),
        ("ereignisse", "Ereignisse", "ereignisse", False),
        ("personen", "Personen", "person", True),
    ],
}
BEREICHE = tuple(STANDARDFELDER)
MEHRFACH_TYPEN = {"auswahl", "person", "ort", "bibelstelle"}


def _text(v) -> str:
    return str(v if v is not None else "").strip()


def _stellen(text: str) -> list[str]:
    """Freie Eingabe "1Mo 12,1-3; Hebr 11,8" -> normalisierte Stellen. Ein Fehler bricht ab."""
    return [parse_ref(p).format() for p in split_refs([text])]


class SteckbriefService:
    def __init__(self, repo: RegisterRepository, felder: SteckbriefRepository):
        self.repo = repo
        self.store = felder
        self._seed_lock = threading.Lock()   # gleichzeitige erste Aufrufe legen die Standardfelder nur einmal an
        self.beziehungen_texte = None   # optional: subject_id -> {person_id: "Ehefrau: Sara; …"} (für das Lexikon)

    # Hilfen
    def _entry(self, entry_id: str) -> RegisterEntry:
        entry = self.repo.get(entry_id)
        if entry is None:
            raise NotFound("Eintrag nicht gefunden.")
        return entry

    def _register_of(self, entry: RegisterEntry) -> Register | None:
        return self.repo.get_register(entry.register_id)

    def _traeger(self, entry_id: str, bereich: str | None = None) -> tuple[RegisterEntry, str]:
        """Eintrag mit Steckbrief (Personenregister) bzw. Ortsbeschreibung (Ortsregister) und sein Bereich."""
        entry = self._entry(entry_id)
        register = self._register_of(entry)
        art = register.art if register else ""
        if art not in BEREICHE or (bereich and art != bereich):
            raise InvalidInput("Einen Steckbrief gibt es nur im Personen- und im Ortsregister.")
        return entry, art

    def _person(self, entry_id: str) -> RegisterEntry:
        return self._traeger(entry_id)[0]

    def _feld(self, feld_id: str) -> FeldDefinition:
        feld = next((f for f in self.store.list_felder() if f.id == feld_id), None)
        if feld is None:
            raise NotFound("Feld nicht gefunden.")
        return feld

    def _gruppe(self, gruppe_id: str) -> Gruppe:
        gruppe = next((g for g in self.store.list_gruppen() if g.id == gruppe_id), None)
        if gruppe is None:
            raise NotFound("Gruppe nicht gefunden.")
        return gruppe

    def _entries_of_art(self, subject_id: str, art: str) -> dict[str, RegisterEntry]:
        ids = {r.id for r in self.repo.list_registers(subject_id) if r.art == art}
        return {e.id: e for e in self.repo.list(subject_id) if e.register_id in ids}

    def _werte_anzahl(self, feld_id: str, subject_id: str) -> int:
        return sum(1 for e in self.repo.list(subject_id) if feld_id in e.steckbrief)

    # Felder
    def felder(self, subject_id: str, bereich: str = "personen") -> list[tuple[FeldDefinition, int]]:
        """Alle Felder des Fachs in ihrer Reihenfolge, mit Zahl der gespeicherten Werte. Legt beim ersten Mal
        die Standardfelder an."""
        subject_id = _text(subject_id)
        if not subject_id:
            raise InvalidInput("Das Fach fehlt.")
        if bereich not in BEREICHE:
            raise InvalidInput("Bereich ist personen oder orte.")
        with self._seed_lock:
            felder = [f for f in self.store.list_felder(subject_id) if f.bereich == bereich]
            if not felder:
                for pos, (key, name, typ, mehrfach) in enumerate(STANDARDFELDER[bereich]):
                    self.store.save_feld(FeldDefinition(subject_id=subject_id, name=name, typ=typ, position=pos,
                                                        standard=key, mehrfach=mehrfach, bereich=bereich))
                felder = [f for f in self.store.list_felder(subject_id) if f.bereich == bereich]
        entries = self.repo.list(subject_id)
        anzahl = {f.id: sum(1 for e in entries if f.id in e.steckbrief) for f in felder}
        return [(f, anzahl[f.id]) for f in sorted(felder, key=lambda f: (f.position, f.name.casefold()))]

    def _check_geltung(self, subject_id: str, geltung: str, gruppe_id: str, eintrag_id: str,
                       bereich: str = "personen") -> tuple[str, str]:
        if geltung not in GELTUNGEN:
            raise InvalidInput("Geltung ist alle, gruppe oder person.")
        if geltung == "gruppe":
            gruppe = self._gruppe(gruppe_id)
            if gruppe.subject_id != subject_id or gruppe.bereich != bereich:
                raise InvalidInput("Die Gruppe gehört zu einem anderen Fach oder Bereich.")
            return gruppe.id, ""
        if geltung == "person":
            entry, _ = self._traeger(eintrag_id, bereich)
            if entry.subject_id != subject_id:
                raise InvalidInput("Der Eintrag gehört zu einem anderen Fach.")
            return "", entry.id
        return "", ""

    def _check_name(self, subject_id: str, name: str, own_id: str = "", bereich: str = "personen") -> str:
        name = _text(name)
        if not name:
            raise InvalidInput("Das Feld braucht einen Namen.")
        if any(f.name.casefold() == name.casefold() and f.id != own_id and f.bereich == bereich
               for f in self.store.list_felder(subject_id)):
            raise InvalidInput(f"Ein Feld „{name}“ gibt es schon.")
        return name

    @staticmethod
    def _optionen(typ: str, optionen: list[str] | None) -> list[str]:
        if typ != "auswahl":
            return []
        liste = list(dict.fromkeys(o for o in (_text(o) for o in (optionen or [])) if o))
        if not liste:
            raise InvalidInput("Eine Auswahl braucht mindestens eine Möglichkeit.")
        return liste

    def create_feld(self, subject_id: str, name: str, typ: str, geltung: str = "alle", gruppe_id: str = "",
                    eintrag_id: str = "", optionen: list[str] | None = None, mehrfach: bool = False,
                    bereich: str = "personen") -> FeldDefinition:
        subject_id = _text(subject_id)
        if typ not in FELDTYPEN:
            raise InvalidInput("Unbekannter Feldtyp.")
        if typ == "beziehungen":   # früherer Feldtyp, jetzt eigener Abschnitt mit Gegenrichtung (BEZIEHUNGEN.md)
            raise InvalidInput("Beziehungen haben im Steckbrief einen eigenen Abschnitt.")
        if bereich not in BEREICHE:
            raise InvalidInput("Bereich ist personen oder orte.")
        name = self._check_name(subject_id, name, bereich=bereich)
        gruppe_id, eintrag_id = self._check_geltung(subject_id, geltung, gruppe_id, eintrag_id, bereich)
        position = max((f.position for f in self.store.list_felder(subject_id) if f.bereich == bereich), default=-1) + 1
        feld = FeldDefinition(subject_id=subject_id, name=name, typ=typ, geltung=geltung, gruppe_id=gruppe_id,
                              eintrag_id=eintrag_id, optionen=self._optionen(typ, optionen),
                              mehrfach=bool(mehrfach) and typ in MEHRFACH_TYPEN, position=position, bereich=bereich)
        self.store.save_feld(feld)
        return feld

    def update_feld(self, feld_id: str, name: str | None = None, optionen: list[str] | None = None,
                    mehrfach: bool | None = None, ausgeblendet: bool | None = None, geltung: str | None = None,
                    gruppe_id: str = "", eintrag_id: str = "") -> FeldDefinition:
        """Umbenennen, Möglichkeiten, mehrfach, ausblenden, Geltung. Werte bleiben immer gespeichert; was Werte
        unlesbar machen würde (benutzte Möglichkeit entfernen, mehrfach aus bei mehreren Werten), wird abgelehnt."""
        feld = self._feld(feld_id)
        entries = [e for e in self.repo.list(feld.subject_id) if feld.id in e.steckbrief]
        if name is not None:
            feld.name = self._check_name(feld.subject_id, name, feld.id, feld.bereich)
        if optionen is not None and feld.typ == "auswahl":
            neu = self._optionen(feld.typ, optionen)
            for e in entries:
                werte = e.steckbrief[feld.id]
                for w in werte if isinstance(werte, list) else [werte]:
                    if w not in neu:
                        n = sum(1 for x in entries if w in (x.steckbrief[feld.id] if isinstance(x.steckbrief[feld.id], list) else [x.steckbrief[feld.id]]))
                        raise InvalidInput(f"„{w}“ ist noch bei {n} {'Person' if n == 1 else 'Personen'} eingetragen.")
            feld.optionen = neu
        if mehrfach is not None and feld.typ in MEHRFACH_TYPEN:
            if not mehrfach and any(isinstance(e.steckbrief[feld.id], list) and len(e.steckbrief[feld.id]) > 1
                                    for e in entries):
                raise InvalidInput("Einige Personen haben hier mehrere Werte. Erst dort auf einen kürzen.")
            if not mehrfach and feld.typ == "auswahl":
                for e in entries:
                    if isinstance(e.steckbrief[feld.id], list):
                        e.steckbrief[feld.id] = e.steckbrief[feld.id][0] if e.steckbrief[feld.id] else ""
                        self.repo.save(e)
            if mehrfach and feld.typ == "auswahl":
                for e in entries:
                    if not isinstance(e.steckbrief[feld.id], list):
                        e.steckbrief[feld.id] = [e.steckbrief[feld.id]]
                        self.repo.save(e)
            feld.mehrfach = mehrfach
        if ausgeblendet is not None:
            feld.ausgeblendet = bool(ausgeblendet)
        if geltung is not None:
            feld.gruppe_id, feld.eintrag_id = self._check_geltung(feld.subject_id, geltung, gruppe_id, eintrag_id, feld.bereich)
            feld.geltung = geltung
        self.store.save_feld(feld)
        return feld

    def delete_feld(self, feld_id: str, bestaetigt: bool = False) -> int:
        """Löscht ein Feld. Hat es noch Werte, nur mit bestaetigt=True; dann gehen diese Werte mit.
        Gibt die Zahl der gelöschten Werte zurück."""
        feld = self._feld(feld_id)
        mit_wert = [e for e in self.repo.list(feld.subject_id) if feld.id in e.steckbrief]
        if mit_wert and not bestaetigt:
            raise InvalidInput(f"„{feld.name}“ ist bei {len(mit_wert)} "
                               f"{'Person' if len(mit_wert) == 1 else 'Personen'} ausgefüllt. Löschen bitte bestätigen.")
        for e in mit_wert:
            e.steckbrief.pop(feld.id, None)
            self.repo.save(e)
        self.store.delete_feld(feld.id)
        return len(mit_wert)

    def reihenfolge(self, subject_id: str, ids: list[str]) -> None:
        alle = self.store.list_felder(subject_id)
        bereich = next((f.bereich for f in alle if f.id in ids), "personen")
        felder = {f.id: f for f in alle if f.bereich == bereich}
        rest = sorted((f for i, f in felder.items() if i not in ids), key=lambda f: f.position)
        for pos, feld in enumerate([felder[i] for i in dict.fromkeys(ids) if i in felder] + rest):
            if feld.position != pos:
                feld.position = pos
                self.store.save_feld(feld)

    # Gruppen
    def gruppen(self, subject_id: str, bereich: str = "personen") -> list[tuple[Gruppe, int]]:
        entries = self.repo.list(subject_id)
        return [(g, sum(1 for e in entries if g.id in e.gruppen))
                for g in sorted(self.store.list_gruppen(subject_id), key=lambda g: g.name.casefold()) if g.bereich == bereich]

    def _check_gruppenname(self, subject_id: str, name: str, own_id: str = "", bereich: str = "personen") -> str:
        name = _text(name)
        if not name:
            raise InvalidInput("Die Gruppe braucht einen Namen.")
        if any(g.name.casefold() == name.casefold() and g.id != own_id and g.bereich == bereich
               for g in self.store.list_gruppen(subject_id)):
            raise InvalidInput(f"Die Gruppe „{name}“ gibt es schon.")
        return name

    def create_gruppe(self, subject_id: str, name: str, bereich: str = "personen") -> Gruppe:
        subject_id = _text(subject_id)
        if not subject_id:
            raise InvalidInput("Das Fach fehlt.")
        if bereich not in BEREICHE:
            raise InvalidInput("Bereich ist personen oder orte.")
        gruppe = Gruppe(subject_id=subject_id, name=self._check_gruppenname(subject_id, name, bereich=bereich), bereich=bereich)
        self.store.save_gruppe(gruppe)
        return gruppe

    def rename_gruppe(self, gruppe_id: str, name: str) -> Gruppe:
        gruppe = self._gruppe(gruppe_id)
        gruppe.name = self._check_gruppenname(gruppe.subject_id, name, gruppe.id, gruppe.bereich)
        self.store.save_gruppe(gruppe)
        return gruppe

    def delete_gruppe(self, gruppe_id: str) -> None:
        gruppe = self._gruppe(gruppe_id)
        eigene = [f.name for f in self.store.list_felder(gruppe.subject_id) if f.geltung == "gruppe" and f.gruppe_id == gruppe.id]
        if eigene:
            raise InvalidInput(f"Die Gruppe hat noch eigene Felder ({', '.join(eigene)}). "
                               "Diese erst löschen oder für alle bzw. eine andere Gruppe freigeben.")
        for e in self.repo.list(gruppe.subject_id):
            if gruppe.id in e.gruppen:
                e.gruppen = [g for g in e.gruppen if g != gruppe.id]
                self.repo.save(e)
        self.store.delete_gruppe(gruppe.id)

    def set_gruppen(self, entry_id: str, gruppen: list[str]) -> RegisterEntry:
        """Ordnet eine Person Gruppen zu. Werte von Feldern, die danach nicht mehr gelten, bleiben gespeichert."""
        entry, bereich = self._traeger(entry_id)
        vorhanden = {g.id for g in self.store.list_gruppen(entry.subject_id) if g.bereich == bereich}
        if any(g not in vorhanden for g in gruppen):
            raise InvalidInput("Unbekannte Gruppe.")
        entry.gruppen = list(dict.fromkeys(gruppen))
        self.repo.save(entry)
        return entry

    # Werte
    def _normalisieren(self, feld: FeldDefinition, wert, entry: RegisterEntry):
        """Prüft und vereinheitlicht einen Wert. Leer -> None (Wert entfernen)."""
        typ = feld.typ
        if wert is None:
            return None
        if typ in ("text", "langtext"):
            return _text(wert) or None
        if typ == "zahl":
            t = _text(wert).replace(",", ".")
            if not t:
                return None
            try:
                return float(t)
            except ValueError:
                raise InvalidInput(f"„{feld.name}“ braucht eine Zahl.") from None
        if typ == "datum":
            t = _text(wert)
            if not t:
                return None
            try:
                return date.fromisoformat(t).isoformat()
            except ValueError:
                raise InvalidInput(f"„{feld.name}“ braucht ein Datum (JJJJ-MM-TT).") from None
        if typ == "auswahl":
            werte = [_text(w) for w in (wert if isinstance(wert, list) else [wert]) if _text(w)]
            for w in werte:
                if w not in feld.optionen:
                    raise InvalidInput(f"„{w}“ ist bei „{feld.name}“ nicht vorgesehen.")
            if feld.mehrfach:
                return list(dict.fromkeys(werte)) or None
            if len(werte) > 1:
                raise InvalidInput(f"Bei „{feld.name}“ ist nur eine Auswahl möglich.")
            return werte[0] if werte else None
        if typ in ("person", "ort"):
            ids = [_text(w) for w in (wert if isinstance(wert, list) else [wert]) if _text(w)]
            erlaubt = self._entries_of_art(entry.subject_id, "personen" if typ == "person" else "orte")
            if any(i not in erlaubt for i in ids):
                raise InvalidInput(f"Bei „{feld.name}“ steht ein Eintrag, der nicht im "
                                   f"{'Personen' if typ == 'person' else 'Orts'}register ist.")
            ids = list(dict.fromkeys(ids))
            if len(ids) > 1 and not feld.mehrfach:
                raise InvalidInput(f"Bei „{feld.name}“ ist nur ein Eintrag möglich.")
            return ids or None
        if typ == "bibelstelle":
            texte = wert if isinstance(wert, list) else [wert]
            stellen = list(dict.fromkeys(s for t in texte for s in _stellen(_text(t))))
            if len(stellen) > 1 and not feld.mehrfach:
                raise InvalidInput(f"Bei „{feld.name}“ ist nur eine Bibelstelle möglich.")
            return stellen or None
        if typ == "beziehungen":
            personen = self._entries_of_art(entry.subject_id, "personen")
            liste = []
            for b in wert if isinstance(wert, list) else []:
                art, pid, name = _text(b.get("art")), _text(b.get("person_id")), _text(b.get("name"))
                if pid and pid not in personen:
                    raise InvalidInput("Eine Beziehung verweist auf eine unbekannte Person.")
                if pid or name:
                    liste.append({"art": art, "person_id": pid, "name": "" if pid else name})
            return liste or None
        if typ == "ereignisse":
            liste = []
            for ev in wert if isinstance(wert, list) else []:
                text, stellen = _text(ev.get("text")), _text(ev.get("stellen"))
                if text or stellen:
                    liste.append({"text": text, "stellen": "; ".join(_stellen(stellen)) if stellen else ""})
            return liste or None
        raise InvalidInput("Unbekannter Feldtyp.")

    def steckbrief(self, entry_id: str) -> dict:
        """Der Steckbrief einer Person: geltende Felder mit Wert, Gruppen und Zahl der verborgenen Werte
        (gespeichert, aber das Feld gilt gerade nicht für sie)."""
        entry, bereich = self._traeger(entry_id)
        felder = [f for f, _ in self.felder(entry.subject_id, bereich)]
        geltend = [f for f in felder if f.gilt_fuer(entry)]
        geltend_ids = {f.id for f in geltend}
        verborgen = sum(1 for fid in entry.steckbrief if fid not in geltend_ids)
        return {"entry": entry, "bereich": bereich, "felder": [(f, entry.steckbrief.get(f.id)) for f in geltend],
                "verborgen": verborgen}

    def set_werte(self, entry_id: str, werte: dict) -> dict:
        """Setzt Werte (nur die genannten Felder). Leere Werte entfernen den Eintrag dieses Feldes."""
        entry, bereich = self._traeger(entry_id)
        felder = {f.id: f for f in self.store.list_felder(entry.subject_id) if f.bereich == bereich}
        neu = dict(entry.steckbrief)
        for feld_id, wert in (werte or {}).items():
            feld = felder.get(feld_id)
            if feld is None or not feld.gilt_fuer(entry):
                raise InvalidInput("Dieses Feld gilt nicht für diese Person.")
            norm = self._normalisieren(feld, wert, entry)
            if norm is None:
                neu.pop(feld_id, None)
            else:
                neu[feld_id] = norm
        entry.steckbrief = neu
        self.repo.save(entry)
        return self.steckbrief(entry.id)

    def entry_deleted(self, entry: RegisterEntry) -> None:
        """Nach dem Löschen einer Person: ihre eigenen Felder (nur für sie) gehen mit."""
        for f in self.store.list_felder(entry.subject_id):
            if f.geltung == "person" and f.eintrag_id == entry.id:
                self.store.delete_feld(f.id)

    def discard_subject(self, subject_id: str) -> None:
        self.store.delete_subject(subject_id)

    # Lexikon
    def _wert_text(self, feld: FeldDefinition, wert, namen: dict[str, str]) -> str:
        if feld.typ in ("person", "ort"):
            return ", ".join(namen.get(i, "(gelöscht)") for i in wert)
        if feld.typ in ("auswahl", "bibelstelle"):
            return "; ".join(wert) if isinstance(wert, list) else str(wert)
        if feld.typ == "zahl":
            return f"{wert:g}"
        if feld.typ == "beziehungen":
            return "; ".join(f"{b['art'] + ': ' if b['art'] else ''}{namen.get(b['person_id'], '(gelöscht)') if b['person_id'] else b['name']}"
                             for b in wert)
        if feld.typ == "ereignisse":
            return "".join(f"\n- {ev['text']}{' (' + ev['stellen'] + ')' if ev['stellen'] else ''}" for ev in wert)
        return str(wert)

    def lexikon_vorschlag(self, entry_id: str) -> dict:
        """So würde der Eintrag im Lexikon aussehen: Wort, Erklärung (aus Steckbrief bzw. Koordinaten) und
        Stellen. Das Lexikon verknüpft nur Stellen mit Vers; Stellen ohne Vers stehen unter „Weitere Stellen“."""
        entry = self._entry(entry_id)
        register = self._register_of(entry)
        art = register.art if register else ""
        if art not in ("personen", "orte"):
            raise InvalidInput("Ins Lexikon lassen sich nur Personen und Orte übernehmen.")
        zeilen: list[str] = []
        namen = {e.id: e.name for e in self.repo.list(entry.subject_id)}
        for feld, wert in self.steckbrief(entry.id)["felder"]:
            if wert in (None, "", []) or feld.ausgeblendet:
                continue
            text = self._wert_text(feld, wert, namen)
            zeilen.append(f"{feld.name}:{text}" if text.startswith("\n") else f"{feld.name}: {text}")
        if art == "personen" and self.beziehungen_texte:
            text = self.beziehungen_texte(entry.subject_id).get(entry.id)
            if text:
                zeilen.append(f"Beziehungen: {text}")
        if art == "orte" and entry.lat is not None:
            zeilen.append(f"Koordinaten: {entry.lat}, {entry.lon}")
        stellen = [r.format() for r in entry.refs if r.verse is not None]
        weitere = [r.format() for r in entry.refs if r.verse is None]
        if weitere:
            zeilen.append("Weitere Stellen: " + "; ".join(weitere))
        return {"entry_id": entry.id, "subject_id": entry.subject_id, "register_id": entry.register_id,
                "register_name": register.name if register else "", "art": art, "wort": entry.name,
                "erklaerung": "\n".join(zeilen), "stellen": stellen, "weitere_stellen": weitere}
