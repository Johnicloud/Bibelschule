"""Anwendungsfälle Beziehungen zwischen Personen (Ehe, Eltern/Kinder, Geschwister …). Modell: BEZIEHUNGEN.md.

Eine Beziehung ist nur einmal gespeichert. Beide Personen sehen sie, die Bezeichnung der Gegenrichtung ergibt
sich aus der Art (Ehefrau Sara bei Abraham = Ehemann Abraham bei Sara). Ändern und Löschen gelten damit für beide.
"""
import logging
import threading

from register_app.application.ports import BeziehungenRepository, RegisterRepository, SteckbriefRepository
from register_app.domain.bible import parse_ref, split_refs
from register_app.domain.errors import InvalidInput, NotFound
from register_app.domain.models import GESCHLECHTER, Beziehung, BeziehungsArt, RegisterEntry, Rolle

log = logging.getLogger(__name__)

# (Schlüssel, Name, Rolle a, Rolle b oder None = gegenseitig). Rolle: (männlich, weiblich, neutral, Mehrzahl)
STANDARDARTEN = [
    ("ehe", "Ehe", ("Ehemann", "Ehefrau", "Ehepartner", "Ehepartner"), None),
    ("eltern", "Eltern und Kinder", ("Vater", "Mutter", "Elternteil", "Eltern"), ("Sohn", "Tochter", "Kind", "Kinder")),
    ("geschwister", "Geschwister", ("Bruder", "Schwester", "Geschwister", "Geschwister"), None),
    ("grosseltern", "Großeltern und Enkel", ("Großvater", "Großmutter", "Großelternteil", "Großeltern"),
     ("Enkel", "Enkelin", "Enkelkind", "Enkel")),
    ("lehrer", "Lehrer und Schüler", ("Lehrer", "Lehrerin", "Lehrer", "Lehrer"),
     ("Schüler / Jünger", "Schülerin / Jüngerin", "Schüler / Jünger", "Schüler und Jünger")),
    ("nachfolge", "Vorgänger und Nachfolger", ("Vorgänger", "Vorgängerin", "Vorgänger", "Vorgänger"),
     ("Nachfolger", "Nachfolgerin", "Nachfolger", "Nachfolger")),
]
FAMILIE = ("ehe", "eltern", "geschwister", "grosseltern")
# Mehrzahl, wenn alle einer Gruppe gleich heißen („Ehefrauen: Hagar, Sara“, „Söhne: Isaak, Ismael“)
MEHRZAHL = {"Ehemann": "Ehemänner", "Ehefrau": "Ehefrauen", "Vater": "Väter", "Mutter": "Mütter", "Sohn": "Söhne",
            "Tochter": "Töchter", "Bruder": "Brüder", "Schwester": "Schwestern", "Großvater": "Großväter",
            "Großmutter": "Großmütter", "Enkelin": "Enkelinnen", "Lehrerin": "Lehrerinnen",
            "Schülerin / Jüngerin": "Schülerinnen / Jüngerinnen", "Vorgängerin": "Vorgängerinnen",
            "Nachfolgerin": "Nachfolgerinnen"}


def gruppen_titel(ansichten: list[dict]) -> str:
    """Titel einer Gruppe gleicher Art und Seite: eine Person = ihre Bezeichnung, alle gleich = deren Mehrzahl,
    gemischt = Mehrzahl der Art (Eltern, Kinder, Ehepartner)."""
    if len(ansichten) == 1:
        return ansichten[0]["rolle"]
    rollen = {v["rolle"] for v in ansichten}
    return ansichten[0]["rolle_mehrzahl"] if len(rollen) == 1 else ansichten[0]["mehrzahl"]

# Alte Freitext-Arten aus dem früheren Feldtyp „beziehungen“ -> (Art, Seite der anderen Person, ihr Geschlecht)
ALTE_ARTEN = {
    "vater": ("eltern", "a", "m"), "mutter": ("eltern", "a", "w"), "eltern": ("eltern", "a", ""),
    "sohn": ("eltern", "b", "m"), "tochter": ("eltern", "b", "w"), "kind": ("eltern", "b", ""),
    "bruder": ("geschwister", "a", "m"), "schwester": ("geschwister", "a", "w"), "geschwister": ("geschwister", "a", ""),
    "ehemann": ("ehe", "a", "m"), "mann": ("ehe", "a", "m"), "ehefrau": ("ehe", "a", "w"), "frau": ("ehe", "a", "w"),
    "ehepartner": ("ehe", "a", ""),
    "großvater": ("grosseltern", "a", "m"), "großmutter": ("grosseltern", "a", "w"),
    "enkel": ("grosseltern", "b", "m"), "enkelin": ("grosseltern", "b", "w"),
    "lehrer": ("lehrer", "a", "m"), "schüler": ("lehrer", "b", "m"), "jünger": ("lehrer", "b", "m"),
    "vorgänger": ("nachfolge", "a", "m"), "nachfolger": ("nachfolge", "b", "m"),
}


def _text(v) -> str:
    return str(v if v is not None else "").strip()


def _rolle(t: tuple) -> Rolle:
    return Rolle(*t)


def _stellen(text) -> list[str]:
    texte = text if isinstance(text, list) else [text]
    return list(dict.fromkeys(parse_ref(p).format() for p in split_refs([_text(t) for t in texte if _text(t)])))


class BeziehungenService:
    def __init__(self, repo: RegisterRepository, store: BeziehungenRepository):
        self.repo = repo
        self.store = store
        self._seed_lock = threading.Lock()

    # Hilfen
    def _personen(self, subject_id: str) -> dict[str, RegisterEntry]:
        ids = {r.id for r in self.repo.list_registers(subject_id) if r.art == "personen"}
        return {e.id: e for e in self.repo.list(subject_id) if e.register_id in ids}

    def _person(self, entry_id: str) -> RegisterEntry:
        entry = self.repo.get(_text(entry_id))
        if entry is None:
            raise NotFound("Person nicht gefunden.")
        register = self.repo.get_register(entry.register_id)
        if not register or register.art != "personen":
            raise InvalidInput("Beziehungen gibt es nur zwischen Personen im Personenregister.")
        return entry

    def _art(self, art_id: str) -> BeziehungsArt:
        art = next((a for a in self.store.list_arten() if a.id == art_id), None)
        if art is None:
            raise NotFound("Beziehungsart nicht gefunden.")
        return art

    def _beziehung(self, beziehung_id: str) -> Beziehung:
        b = next((x for x in self.store.list() if x.id == beziehung_id), None)
        if b is None:
            raise NotFound("Beziehung nicht gefunden.")
        return b

    # Arten
    def arten(self, subject_id: str) -> list[BeziehungsArt]:
        """Alle Arten des Fachs. Beim ersten Aufruf werden die vorgegebenen angelegt."""
        subject_id = _text(subject_id)
        if not subject_id:
            raise InvalidInput("Das Fach fehlt.")
        with self._seed_lock:
            arten = self.store.list_arten(subject_id)
            if not arten:
                for pos, (key, name, a, b) in enumerate(STANDARDARTEN):
                    self.store.save_art(BeziehungsArt(subject_id=subject_id, name=name, rolle_a=_rolle(a),
                                                      rolle_b=_rolle(b or a), gegenseitig=b is None,
                                                      standard=key, position=pos))
                arten = self.store.list_arten(subject_id)
        return sorted(arten, key=lambda a: (a.position, a.name.casefold()))

    def _standard(self, subject_id: str, key: str) -> BeziehungsArt:
        return next(a for a in self.arten(subject_id) if a.standard == key)

    def create_art(self, subject_id: str, rolle_a: str, rolle_b: str = "", gegenseitig: bool = False,
                   name: str = "") -> BeziehungsArt:
        """Eigene Art, z. B. „Onkel“ ↔ „Neffe / Nichte“ oder gegenseitig „Freund“."""
        a, b = _text(rolle_a), _text(rolle_b)
        if not a:
            raise InvalidInput("Die Beziehung braucht eine Bezeichnung.")
        if not gegenseitig and not b:
            raise InvalidInput("Bitte auch die Gegenrichtung angeben, z. B. Onkel ↔ Neffe / Nichte.")
        name = _text(name) or (a if gegenseitig else f"{a} und {b}")
        arten = self.arten(subject_id)
        if any(x.name.casefold() == name.casefold() for x in arten):
            raise InvalidInput(f"Die Beziehungsart „{name}“ gibt es schon.")
        art = BeziehungsArt(subject_id=_text(subject_id), name=name, rolle_a=Rolle(a, a, a, a),
                            rolle_b=Rolle(a, a, a, a) if gegenseitig else Rolle(b, b, b, b),
                            gegenseitig=bool(gegenseitig), position=max((x.position for x in arten), default=-1) + 1)
        self.store.save_art(art)
        return art

    def delete_art(self, art_id: str, bestaetigt: bool = False) -> int:
        """Löscht eine Art. Wird sie noch benutzt, nur mit bestaetigt=True; dann gehen diese Beziehungen mit."""
        art = self._art(art_id)
        benutzt = [b for b in self.store.list(art.subject_id) if b.art_id == art.id]
        if benutzt and not bestaetigt:
            raise InvalidInput(f"„{art.name}“ ist noch bei {len(benutzt)} "
                               f"{'Beziehung' if len(benutzt) == 1 else 'Beziehungen'} eingetragen. Löschen bitte bestätigen.")
        for b in benutzt:
            self.store.delete(b.id)
        self.store.delete_art(art.id)
        return len(benutzt)

    # Beziehungen
    def _neue_person(self, vorlage: RegisterEntry, name: str, stellen: list[str]) -> RegisterEntry:
        """Legt eine Person im Register der Vorlage an (gibt es den Namen dort schon, wird sie genommen)."""
        probe = RegisterEntry(subject_id=vorlage.subject_id, register_id=vorlage.register_id, name=name)
        vorhanden = next((e for e in self.repo.list(vorlage.subject_id)
                          if e.register_id == vorlage.register_id and e.name_key == probe.name_key), None)
        if vorhanden:
            return vorhanden
        probe.add_refs([parse_ref(s) for s in stellen])
        self.repo.save(probe)
        return probe

    def _geschlecht_merken(self, art: BeziehungsArt, person: RegisterEntry, andere: RegisterEntry, geschlecht: str) -> None:
        """„Ehefrau: Sara“ sagt, dass Sara eine Frau ist. Bekannte Angaben werden nie überschrieben.
        Bei der Ehe ist dann auch das Geschlecht der Person selbst klar (das andere)."""
        if geschlecht not in ("m", "w"):
            return
        if not andere.geschlecht:
            andere.geschlecht = geschlecht
            self.repo.save(andere)
        if art.standard == "ehe" and not person.geschlecht:
            person.geschlecht = "w" if geschlecht == "m" else "m"
            self.repo.save(person)

    def _pruefen(self, b: Beziehung, art: BeziehungsArt) -> None:
        if b.a_id == b.b_id:
            raise InvalidInput("Eine Person kann nicht mit sich selbst verknüpft werden.")
        for x in self.store.list(b.subject_id):
            if x.id != b.id and x.art_id == b.art_id and {x.a_id, x.b_id} == {b.a_id, b.b_id}:
                raise InvalidInput("Diese Beziehung gibt es schon.")

    def _setzen(self, b: Beziehung, person: RegisterEntry, art_id: str, seite: str, andere_id: str,
                neue_person: str, geschlecht: str, stellen, notiz: str) -> Beziehung:
        art = self._art(_text(art_id))
        if art.subject_id != person.subject_id:
            raise InvalidInput("Die Beziehungsart gehört zu einem anderen Fach.")
        if geschlecht not in GESCHLECHTER:
            raise InvalidInput("Geschlecht ist m, w oder leer.")
        norm = _stellen(stellen) if stellen else []
        if _text(andere_id):
            andere = self._person(andere_id)
            if andere.subject_id != person.subject_id:
                raise InvalidInput("Die Person gehört zu einem anderen Fach.")
        elif _text(neue_person):
            andere = None   # erst nach der Prüfung anlegen
        else:
            raise InvalidInput("Bitte eine Person wählen oder einen Namen eingeben.")
        if seite not in ("a", "b") and not art.gegenseitig:
            raise InvalidInput("Seite ist a oder b.")
        if andere is None:
            andere = self._neue_person(person, _text(neue_person), norm)
        b.art_id = art.id
        b.a_id, b.b_id = (person.id, andere.id) if art.gegenseitig or seite == "b" else (andere.id, person.id)
        b.stellen, b.notiz = norm, _text(notiz)
        self._pruefen(b, art)
        self.store.save(b)
        self._geschlecht_merken(art, person, andere, geschlecht)
        return b

    def anlegen(self, person_id: str, art_id: str, seite: str = "a", andere_id: str = "", neue_person: str = "",
                geschlecht: str = "", stellen="", notiz: str = "") -> Beziehung:
        """Verknüpft person_id mit einer anderen Person. seite = Seite der anderen Person in der Art
        (bei Eltern/Kinder: a = Vater/Mutter, b = Sohn/Tochter), geschlecht = ihr Geschlecht, falls aus der
        gewählten Bezeichnung bekannt. Ohne andere_id wird neue_person im Register von person_id angelegt."""
        person = self._person(person_id)
        b = Beziehung(subject_id=person.subject_id, art_id="", a_id="", b_id="")
        return self._setzen(b, person, art_id, seite, andere_id, neue_person, geschlecht, stellen, notiz)

    def aendern(self, beziehung_id: str, person_id: str, art_id: str, seite: str = "a", andere_id: str = "",
                neue_person: str = "", geschlecht: str = "", stellen="", notiz: str = "") -> Beziehung:
        """Ändert eine Beziehung aus Sicht von person_id (eine der beiden Personen). Gilt für beide Seiten."""
        b = self._beziehung(beziehung_id)
        if person_id not in (b.a_id, b.b_id):
            raise InvalidInput("Die Beziehung gehört nicht zu dieser Person.")
        kopie = Beziehung(**{**b.__dict__})
        return self._setzen(kopie, self._person(person_id), art_id, seite, andere_id, neue_person, geschlecht, stellen, notiz)

    def loeschen(self, beziehung_id: str) -> None:
        self.store.delete(self._beziehung(beziehung_id).id)

    def set_geschlecht(self, entry_id: str, geschlecht: str) -> RegisterEntry:
        if geschlecht not in GESCHLECHTER:
            raise InvalidInput("Geschlecht ist m, w oder leer.")
        person = self._person(entry_id)
        person.geschlecht = geschlecht
        self.repo.save(person)
        return person

    def ansicht(self, b: Beziehung, person_id: str, arten: dict[str, BeziehungsArt],
                personen: dict[str, RegisterEntry]) -> dict:
        """Die Beziehung aus Sicht von person_id: wer ist die andere Person und wie heißt sie hier."""
        art = arten[b.art_id]
        andere_id, seite = b.andere(person_id)
        andere = personen.get(andere_id)
        selbst = personen.get(person_id)
        rolle = art.rolle_a if seite == "a" else art.rolle_b
        eigene = art.rolle_b if seite == "a" else art.rolle_a
        return {"id": b.id, "art_id": art.id, "art_name": art.name, "standard": art.standard,
                "gegenseitig": art.gegenseitig, "seite": seite,
                "rolle": rolle.fuer(andere.geschlecht if andere else ""), "mehrzahl": rolle.mehrzahl,
                "rolle_mehrzahl": MEHRZAHL.get(rolle.fuer(andere.geschlecht if andere else ""), rolle.mehrzahl),
                "eigene_rolle": eigene.fuer(selbst.geschlecht if selbst else ""),
                "andere": {"id": andere_id, "name": andere.name if andere else "(gelöscht)",
                           "register_id": andere.register_id if andere else "",
                           "geschlecht": andere.geschlecht if andere else ""},
                "stellen": b.stellen, "notiz": b.notiz}

    def fuer_person(self, entry_id: str) -> dict:
        """Alle Beziehungen einer Person, sortiert nach Art und Name, dazu ihr Geschlecht."""
        person = self._person(entry_id)
        arten = {a.id: a for a in self.arten(person.subject_id)}
        personen = self._personen(person.subject_id)
        liste = [self.ansicht(b, person.id, arten, personen) for b in self.store.list(person.subject_id)
                 if person.id in (b.a_id, b.b_id) and b.art_id in arten]
        reihenfolge = {a.id: a.position for a in arten.values()}
        liste.sort(key=lambda x: (reihenfolge[x["art_id"]], x["seite"], x["andere"]["name"].casefold()))
        return {"person": {"id": person.id, "name": person.name, "geschlecht": person.geschlecht}, "beziehungen": liste}

    def texte(self, subject_id: str) -> dict[str, str]:
        """Für Export und Lexikon: Person -> „Ehefrau: Sara; Kinder: Isaak, Ismael“."""
        arten = {a.id: a for a in self.store.list_arten(subject_id)}
        personen = self._personen(subject_id)
        gruppen: dict[str, dict[tuple, list]] = {}
        for b in self.store.list(subject_id):
            if b.art_id not in arten:
                continue
            for pid in (b.a_id, b.b_id):
                v = self.ansicht(b, pid, arten, personen)
                key = (arten[b.art_id].position, v["art_id"], v["seite"])
                gruppen.setdefault(pid, {}).setdefault(key, []).append(v)
        out = {}
        for pid, g in gruppen.items():
            teile = []
            for key in sorted(g):
                vs = sorted(g[key], key=lambda v: v["andere"]["name"].casefold())
                titel = gruppen_titel(vs)
                teile.append(f"{titel}: {', '.join(v['andere']['name'] for v in vs)}")
            out[pid] = "; ".join(teile)
        return out

    def anzahl_je_person(self, subject_id: str | None = None) -> dict[str, int]:
        n: dict[str, int] = {}
        for b in self.store.list(subject_id):
            for pid in (b.a_id, b.b_id):
                n[pid] = n.get(pid, 0) + 1
        return n

    def person_geloescht(self, entry: RegisterEntry) -> int:
        """Nach dem Löschen einer Person gehen ihre Beziehungen mit (bei beiden Seiten)."""
        weg = [b for b in self.store.list(entry.subject_id) if entry.id in (b.a_id, b.b_id)]
        for b in weg:
            self.store.delete(b.id)
        return len(weg)

    def discard_subject(self, subject_id: str) -> None:
        self.store.delete_subject(subject_id)

    # Migration
    def migrate_feld(self, felder: SteckbriefRepository) -> dict:
        """Übernimmt Werte des früheren Feldtyps „beziehungen“ ([{art, person_id, name}] am Eintrag) als echte
        Beziehungen und löscht danach das Feld samt Werten. Gefahrlos mehrfach: ohne solche Felder passiert nichts.
        Freie Namen werden als Person im selben Register angelegt, unbekannte Arten als eigene Art."""
        stand = {"felder": 0, "beziehungen": 0, "neue_personen": 0, "neue_arten": 0, "doppelt": 0}
        for feld in [f for f in felder.list_felder() if f.typ == "beziehungen"]:
            stand["felder"] += 1
            for entry in [e for e in self.repo.list(feld.subject_id) if feld.id in e.steckbrief]:
                for alt in entry.steckbrief.get(feld.id) or []:
                    stand_vorher = len(self._personen(entry.subject_id))
                    label = _text(alt.get("art"))
                    key, seite, geschlecht = ALTE_ARTEN.get(label.casefold(), (None, "a", ""))
                    if key:
                        art = self._standard(entry.subject_id, key)
                    else:
                        name = label or "Beziehung"
                        art = next((a for a in self.arten(entry.subject_id) if a.name.casefold() == name.casefold()), None)
                        if art is None:
                            art = self.create_art(entry.subject_id, name, f"{name} (Gegenseite)", name=name)
                            stand["neue_arten"] += 1
                    try:
                        self.anlegen(entry.id, art.id, seite, andere_id=_text(alt.get("person_id")),
                                     neue_person=_text(alt.get("name")), geschlecht=geschlecht)
                        stand["beziehungen"] += 1
                    except (InvalidInput, NotFound) as e:
                        stand["doppelt"] += 1
                        log.warning("Beziehung von %s nicht übernommen: %s (%s)", entry.name, alt, e)
                    stand["neue_personen"] += len(self._personen(entry.subject_id)) - stand_vorher
                frisch = self.repo.get(entry.id)   # anlegen() kann das Geschlecht gesetzt haben
                frisch.steckbrief.pop(feld.id, None)
                self.repo.save(frisch)
            felder.delete_feld(feld.id)
        return stand
