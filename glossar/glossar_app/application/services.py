"""Anwendungsfälle. Kennen nur Domäne und Ports."""
import logging

from glossar_app.application.ports import BibelVerweise, GlossarRepository, KategorienRepository
from glossar_app.domain.bible import Stelle, parse_ref
from glossar_app.domain.errors import InvalidInput, NotFound
from glossar_app.domain.kategorien import BEGRIFF, FESTE, Kategorie, einordnen, kategorie_aus_register_art, neuer_schluessel
from glossar_app.domain.models import GlossarEintrag, RegisterVerweis, Stellenverweis
from glossar_app.domain.namen import vergleiche

log = logging.getLogger(__name__)


def _parse_stellen(texte: list[str]) -> list[str]:
    """Freie Eingaben wie 'Joh 3,16' zu kanonischen Adressen ('Joh.3.16'), ohne Doppelte, in Bibelreihenfolge.
    Verweise brauchen immer einen Vers (kein ganzes Kapitel, siehe Stelle)."""
    kanonisch: list[str] = []
    for text in texte:
        text = (text or "").strip()
        if not text:
            continue
        ref = parse_ref(text)
        if ref.verse is None:
            raise InvalidInput(f"Für einen Verweis fehlt der Vers („{text}“, z. B. „Joh 3,16“ statt „Joh 3“).")
        stelle = Stelle(ref.book, ref.chapter, ref.verse).format()
        if stelle not in kanonisch:
            kanonisch.append(stelle)
    return kanonisch


class _KategorienImSpeicher(KategorienRepository):
    def __init__(self): self._k: list[Kategorie] = []
    def list(self): return list(self._k)
    def save_all(self, kategorien): self._k = list(kategorien)


class GlossarService:
    def __init__(self, repo: GlossarRepository, verweise: BibelVerweise, kategorien: KategorienRepository | None = None):
        self.repo = repo
        self.verweise = verweise
        self.kategorien_repo = kategorien or _KategorienImSpeicher()

    # --- Kategorien (Person, Ort, Begriff und eigene) ---
    def kategorien(self) -> list[Kategorie]:
        return [*FESTE, *self.kategorien_repo.list()]

    def _kategorie_pruefen(self, schluessel: str | None, standard: str | None = BEGRIFF) -> str | None:
        schluessel = (schluessel or "").strip()
        if not schluessel:
            return standard
        if schluessel not in {k.schluessel for k in self.kategorien()}:
            raise InvalidInput(f"Unbekannte Kategorie „{schluessel}“.")
        return schluessel

    def kategorie_anlegen(self, name: str, mehrzahl: str = "") -> Kategorie:
        name = (name or "").strip()
        if not name:
            raise InvalidInput("Der Name der Kategorie darf nicht leer sein.")
        alle = self.kategorien()
        gleich = next((k for k in alle if name.casefold() in (k.name.casefold(), k.mehrzahl.casefold())), None)
        if gleich:
            return gleich
        k = Kategorie(neuer_schluessel(name, {x.schluessel for x in alle}), name, (mehrzahl or "").strip() or name, True)
        self.kategorien_repo.save_all([*self.kategorien_repo.list(), k])
        return k

    def kategorie_loeschen(self, schluessel: str) -> int:
        """Löscht eine eigene Kategorie; ihre Einträge werden wieder „Begriff“. Gibt deren Anzahl zurück."""
        eigene = self.kategorien_repo.list()
        if schluessel not in {k.schluessel for k in eigene}:
            if schluessel in {k.schluessel for k in FESTE}:
                raise InvalidInput("Person, Ort und Begriff lassen sich nicht löschen.")
            raise NotFound("Kategorie nicht gefunden.")
        betroffen = [e for e in self.repo.list() if e.kategorie == schluessel]
        for e in betroffen:
            e.kategorie = BEGRIFF
            self.repo.save(e)
        self.kategorien_repo.save_all([k for k in eigene if k.schluessel != schluessel])
        return len(betroffen)

    def kategorie_setzen(self, eintrag_id: str, schluessel: str) -> GlossarEintrag:
        eintrag = self.get(eintrag_id)
        eintrag.kategorie = self._kategorie_pruefen(schluessel)
        self.repo.save(eintrag)
        return eintrag

    def einordnen(self, register_arten: dict[str, str], register_namen: list[tuple[str, str]],
                  nur_begriffe: bool = True, trocken: bool = False) -> dict[str, int]:
        """Automatische Einordnung (siehe glossar_app.domain.kategorien.einordnen). nur_begriffe: nur Einträge, die noch
        „Begriff“ sind, anfassen (eigene Wahl bleibt). Gibt die Zahlen je Kategorie und Grund zurück."""
        eintraege = self.repo.list()
        kandidaten = [e for e in eintraege if not nur_begriffe or e.kategorie == BEGRIFF]
        vorschlag = einordnen(kandidaten, register_arten, register_namen)
        zahlen: dict[str, int] = {}
        for e in kandidaten:
            kat, grund = vorschlag[e.id]
            zahlen[f"grund:{grund}"] = zahlen.get(f"grund:{grund}", 0) + 1
            if kat != e.kategorie and not trocken:
                e.kategorie = kat
                self.repo.save(e)
        for e in (eintraege if trocken else self.repo.list()):
            kat = vorschlag[e.id][0] if trocken and e.id in vorschlag else e.kategorie
            zahlen[kat] = zahlen.get(kat, 0) + 1
        return zahlen

    def _verweis_anlegen_sicher(self, stelle: str, referenz: str, titel: str) -> str | None:
        """Best effort: ein kurz nicht erreichbarer Bibel-Dienst darf das Anlegen/Ändern eines Glossar-Eintrags
        nicht verhindern – die Stelle selbst bleibt in jedem Fall gültig (siehe Domänen-Docstring)."""
        try:
            return self.verweise.anlegen(stelle, referenz, titel)
        except Exception as e:
            log.warning("Verweis beim Bibel-Dienst nicht angelegt (%s): %s", stelle, e)
            return None

    def _verweis_loeschen_sicher(self, verweis_id: str | None) -> None:
        if not verweis_id:
            return
        try:
            self.verweise.loeschen(verweis_id)
        except Exception as e:
            log.warning("Verweis beim Bibel-Dienst nicht gelöscht (%s): %s", verweis_id, e)

    def list_entries(self) -> list[GlossarEintrag]:
        return sorted(self.repo.list(), key=lambda e: e.sort_key)

    def get(self, eintrag_id: str) -> GlossarEintrag:
        eintrag = self.repo.get(eintrag_id)
        if eintrag is None:
            raise NotFound("Glossar-Eintrag nicht gefunden.")
        return eintrag

    def create(self, wort: str, transliteration: str, erklaerung: str, stellen_text: list[str],
               kategorie: str | None = None) -> GlossarEintrag:
        wort = (wort or "").strip()
        if not wort:
            raise InvalidInput("Das griechische Wort darf nicht leer sein.")
        kanonisch = _parse_stellen(stellen_text)
        eintrag = GlossarEintrag(wort=wort, transliteration=(transliteration or "").strip(),
                                  erklaerung=(erklaerung or "").strip(), kategorie=self._kategorie_pruefen(kategorie))
        eintrag.stellen = [Stellenverweis(s, self._verweis_anlegen_sicher(s, eintrag.id, wort)) for s in kanonisch]
        self.repo.save(eintrag)
        return eintrag

    def update(self, eintrag_id: str, wort: str, transliteration: str, erklaerung: str,
                stellen_text: list[str], kategorie: str | None = None) -> GlossarEintrag:
        """kategorie None = unverändert (z. B. „Stellen übernehmen“ oder Zusammenführen schicken sie nicht mit)."""
        eintrag = self.get(eintrag_id)
        wort = (wort or "").strip()
        if not wort:
            raise InvalidInput("Das griechische Wort darf nicht leer sein.")
        kanonisch = _parse_stellen(stellen_text)
        neue_kategorie = self._kategorie_pruefen(kategorie, standard=None)

        bisherige = {s.stelle: s for s in eintrag.stellen}
        neue_stellen = []
        for s in kanonisch:
            if s in bisherige:
                neue_stellen.append(bisherige.pop(s))
            else:
                neue_stellen.append(Stellenverweis(s, self._verweis_anlegen_sicher(s, eintrag.id, wort)))
        for uebrig in bisherige.values():   # nicht mehr genannte Stellen: Verweis beim Bibel-Dienst aufräumen
            self._verweis_loeschen_sicher(uebrig.verweis_id)

        eintrag.wort = wort
        eintrag.transliteration = (transliteration or "").strip()
        eintrag.erklaerung = (erklaerung or "").strip()
        eintrag.stellen = neue_stellen
        if neue_kategorie:
            eintrag.kategorie = neue_kategorie
        self.repo.save(eintrag)
        return eintrag

    def delete(self, eintrag_id: str) -> None:
        eintrag = self.get(eintrag_id)
        for s in eintrag.stellen:
            self._verweis_loeschen_sicher(s.verweis_id)
        self.repo.delete(eintrag_id)

    def register_verweis_hinzufuegen(self, eintrag_id: str, subject_id: str, register_id: str,
                                      register_eintrag_id: str, art: str = "") -> GlossarEintrag:
        """art = Art des Registers (personen/orte). Ist der Eintrag noch „Begriff“, bekommt er daraus seine Kategorie
        (Übernahme „Ins Lexikon“); eine schon gewählte andere Kategorie bleibt."""
        eintrag = self.get(eintrag_id)
        aus_art = kategorie_aus_register_art(art)
        if aus_art and eintrag.kategorie == BEGRIFF:
            eintrag.kategorie = aus_art
        subject_id, register_id, register_eintrag_id = subject_id.strip(), register_id.strip(), register_eintrag_id.strip()
        if not subject_id or not register_id or not register_eintrag_id:
            raise InvalidInput("Fach, Register und Eintrag müssen angegeben sein.")
        if any(r.subject_id == subject_id and r.register_id == register_id and r.eintrag_id == register_eintrag_id
               for r in eintrag.register_verweise):
            if aus_art:
                self.repo.save(eintrag)
            return eintrag   # schon verknüpft, kein zweiter Verweis auf dasselbe
        eintrag.register_verweise.append(RegisterVerweis(subject_id, register_id, register_eintrag_id))
        self.repo.save(eintrag)
        return eintrag

    def register_verweis_entfernen(self, eintrag_id: str, verweis_id: str) -> GlossarEintrag:
        eintrag = self.get(eintrag_id)
        eintrag.register_verweise = [r for r in eintrag.register_verweise if r.id != verweis_id]
        self.repo.save(eintrag)
        return eintrag

    def aehnliche(self, name: str, subject_id: str = "", register_id: str = "",
                  register_eintrag_id: str = "") -> list[tuple[GlossarEintrag, str, float]]:
        """Mögliche Duplikate für einen Namen aus dem Register, beste zuerst: „verknuepft“ (verweist schon auf
        diesen Register-Eintrag), „gleich“ (gleicher Name nach Normalisierung) oder „aehnlich“."""
        treffer = []
        for e in self.repo.list():
            if register_eintrag_id and any(r.eintrag_id == register_eintrag_id and r.register_id == register_id
                                           and r.subject_id == subject_id for r in e.register_verweise):
                treffer.append((e, "verknuepft", 1.01))
                continue
            v = vergleiche(name, e.wort)
            if v:
                treffer.append((e, v[0], v[1]))
        return sorted(treffer, key=lambda t: (-t[2], t[0].sort_key))
