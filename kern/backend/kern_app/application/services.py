"""Anwendungsfälle des Kerns. Kennen nur Domäne und Ports."""
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from kern_app.application.ports import ServiceGateway, SubjectRepository
from kern_app.domain.errors import InvalidInput, NotFound
from kern_app.domain.models import ARTEN, Aufgabe, Subject


# Diese Namen gehören dem Kern selbst und dürfen kein Dienst sein.
RESERVED = {"subjects", "services", "sync", "overview", "registry", "health", "docs", "openapi.json", "redoc", "noten"}
SERVICE_NAME = re.compile(r"^[a-z][a-z0-9-]{1,30}$")


def _clean(text: str) -> str:
    text = (text or "").strip()
    if not text:
        raise InvalidInput("Der Name darf nicht leer sein.")
    return text


def _sort_key(name: str) -> str:
    """Alphabetisch nach deutscher Regel: Ä wie A, Ö wie O, Ü wie U; Groß/Klein egal."""
    t = unicodedata.normalize("NFKD", name).casefold()
    return "".join(c for c in t if not unicodedata.combining(c))


class SubjectService:
    def __init__(self, subjects: SubjectRepository, gateway: ServiceGateway, status_ttl: float = 0.0):
        self.subjects = subjects
        self.gateway = gateway
        self.status_ttl = status_ttl              # Sekunden, wie lange der Dienststatus als frisch gilt (0 = immer live)
        self._status_lock = threading.Lock()
        self._status_cache: tuple[float, list[dict]] | None = None
        self._status_refreshing = False

    def _subject(self, subject_id: str) -> Subject:
        subject = self.subjects.get(subject_id)
        if subject is None:
            raise NotFound("Fach nicht gefunden.")
        return subject

    def _fan_out(self, fn) -> dict[str, bool]:
        names = self.gateway.names()
        with ThreadPoolExecutor(max_workers=max(len(names), 1)) as pool:
            return dict(zip(names, pool.map(fn, names)))

    def _check_unique(self, name: str, own_id: str | None = None) -> None:
        if any(s.name.casefold() == name.casefold() and s.id != own_id for s in self.subjects.list()):
            raise InvalidInput("Dieses Fach gibt es schon.")

    # Fächer
    def list_subjects(self) -> list[Subject]:
        return sorted(self.subjects.list(), key=lambda s: _sort_key(s.name))

    def get_subject(self, subject_id: str) -> Subject:
        return self._subject(subject_id)

    def create_subject(self, name: str, aufgaben: list[str] = (), se: float | None = None) -> tuple[Subject, dict[str, bool]]:
        name = _clean(name)
        self._check_unique(name)
        titel = [_clean(t) for t in aufgaben if (t or "").strip()]
        subject = Subject(name=name, aufgaben=[Aufgabe(titel=t) for t in titel], se=se)
        self.subjects.save(subject)
        return subject, self._fan_out(lambda s: self.gateway.put_subject(s, subject.id, subject.name))

    def rename_subject(self, subject_id: str, name: str) -> tuple[Subject, dict[str, bool]]:
        subject = self._subject(subject_id)
        name = _clean(name)
        self._check_unique(name, subject.id)
        subject.name = name
        self.subjects.save(subject)
        return subject, self._fan_out(lambda s: self.gateway.put_subject(s, subject.id, subject.name))

    def set_se(self, subject_id: str, se: float | None) -> Subject:
        """Studieneinheiten (SE) des Fachs; Credits = se * 1.5 (neues System) werden nur angezeigt, nicht gespeichert."""
        subject = self._subject(subject_id)
        subject.se = se
        self.subjects.save(subject)
        return subject

    def set_note(self, subject_id: str, note: float | None) -> Subject:
        """Abschlussnote des Fachs, deutsche Notenskala 1,0 (sehr gut) bis 5,0 (nicht ausreichend)."""
        if note is not None and not 1.0 <= note <= 5.0:
            raise InvalidInput("Die Note liegt zwischen 1,0 und 5,0.")
        subject = self._subject(subject_id)
        subject.note = note
        self.subjects.save(subject)
        return subject

    def notenuebersicht(self) -> dict:
        """Allgemeine Auswertung aller benoteten Fächer: Durchschnitt gewichtet nach Studieneinheiten (SE);
        Fächer ohne SE zählen dabei wie ein Fach mit einer SE (gleiches Vorgehen wie bei der Aufgaben-Gewichtung:
        vorhandene Gewichte zählen entsprechend mehr, fehlende wie ein normaler Anteil)."""
        benotet = [s for s in self.subjects.list() if s.note is not None]
        gewicht = lambda s: s.se if s.se else 1
        summe_gewicht = sum(gewicht(s) for s in benotet)
        durchschnitt = round(sum(s.note * gewicht(s) for s in benotet) / summe_gewicht, 2) if benotet else None
        faecher = sorted(({"id": s.id, "name": s.name, "note": s.note, "se": s.se} for s in benotet),
                         key=lambda f: _sort_key(f["name"]))
        return {"durchschnitt": durchschnitt, "anzahl": len(benotet), "faecher": faecher}

    def delete_subject(self, subject_id: str) -> dict[str, bool]:
        subject = self._subject(subject_id)
        self.subjects.delete(subject.id)
        return self._fan_out(lambda s: self.gateway.delete_subject(s, subject.id))

    # Aufgaben: der Umfang eines Fachs (z. B. aus dem Aufgabenblatt)
    def _aufgabe(self, subject: Subject, aufgabe_id: str) -> Aufgabe:
        for a in subject.aufgaben:
            if a.id == aufgabe_id:
                return a
        raise NotFound("Aufgabe nicht gefunden.")

    @staticmethod
    def _pruefe_aufgabe(a: Aufgabe) -> None:
        """Ein Standard für alle Arten: dieselben Regeln beim Anlegen und beim Bearbeiten."""
        a.titel = _clean(a.titel)
        if a.art not in ARTEN:
            raise InvalidInput("Diese Art von Aufgabe gibt es nicht.")
        a.frist = (a.frist or "").strip() or None
        if a.gewichtung is not None and not 0 < a.gewichtung <= 100:
            raise InvalidInput("Die Gewichtung muss zwischen 0 und 100 Prozent liegen.")
        for wert, name in ((a.soll, "Der Umfang"), (a.ist, "Der erreichte Stand")):
            if wert is not None and wert < 0:
                raise InvalidInput(f"{name} darf nicht negativ sein.")
        a.notiz = (a.notiz or "").strip()
        a.set_name = (a.set_name or "").strip()
        a.formular = (a.formular or "").strip()
        if a.formular not in ("", "standard", "angefragt") and not a.formular.startswith("skript:"):
            raise InvalidInput("Dieses Formular ist unbekannt.")
        a.einheit = (a.einheit or "").strip()

    def add_aufgabe(self, subject_id: str, titel: str, frist: str | None = None,
                     gewichtung: float | None = None, art: str = "allgemein", zaehlt: bool = True, notiz: str = "",
                     soll: float | None = None, ist: float | None = None, einheit: str = "", set_name: str = "",
                     formular: str = "", pensum_id: str | None = None) -> Subject:
        subject = self._subject(subject_id)
        aufgabe = Aufgabe(titel=titel, frist=frist, gewichtung=gewichtung, art=art, zaehlt=zaehlt, notiz=notiz,
                          soll=soll, ist=ist, einheit=einheit, set_name=set_name, formular=formular, pensum_id=pensum_id or None)
        self._pruefe_aufgabe(aufgabe)
        subject.aufgaben.append(aufgabe)
        self.subjects.save(subject)
        return subject

    BEARBEITBAR = ("titel", "art", "frist", "gewichtung", "erledigt", "zaehlt", "notiz", "soll", "ist", "einheit", "set_name", "formular")

    def update_aufgabe(self, subject_id: str, aufgabe_id: str, **felder) -> Subject:
        """Aufgabe bearbeiten: nur die genannten Felder ändern sich (leer/None entfernt Frist, Gewichtung, Umfang …).
        Eine abgelehnte Änderung lässt die Aufgabe unverändert."""
        unbekannt = set(felder) - set(self.BEARBEITBAR)
        if unbekannt:
            raise InvalidInput(f"Unbekannte Angabe: {', '.join(sorted(unbekannt))}.")
        subject = self._subject(subject_id)
        aufgabe = self._aufgabe(subject, aufgabe_id)
        vorher = dict(vars(aufgabe))
        for name, wert in felder.items():
            setattr(aufgabe, name, wert)
        try:
            self._pruefe_aufgabe(aufgabe)
        except InvalidInput:
            vars(aufgabe).update(vorher)
            raise
        self.subjects.save(subject)
        return subject

    def set_aufgabe_erledigt(self, subject_id: str, aufgabe_id: str, erledigt: bool) -> Subject:
        subject = self._subject(subject_id)
        self._aufgabe(subject, aufgabe_id).erledigt = erledigt
        self.subjects.save(subject)
        return subject

    def delete_aufgabe(self, subject_id: str, aufgabe_id: str) -> Subject:
        subject = self._subject(subject_id)
        self._aufgabe(subject, aufgabe_id)
        subject.aufgaben = [a for a in subject.aufgaben if a.id != aufgabe_id]
        self.subjects.save(subject)
        return subject

    def set_aufgabe_pensum(self, subject_id: str, aufgabe_id: str, pensum_id: str | None) -> Subject:
        """Verknüpft eine Aufgabe mit einem Pensum des Lesenachweis-Diensts (oder löst die Verknüpfung, pensum_id=None).
        Die Übersicht zeigt dann für diese Aufgabe den echten Lesestatus statt eines einfachen Häkchens."""
        subject = self._subject(subject_id)
        self._aufgabe(subject, aufgabe_id).pensum_id = pensum_id or None
        self.subjects.save(subject)
        return subject

    def set_aktive_dienste(self, subject_id: str, dienste: list[str]) -> Subject:
        subject = self._subject(subject_id)
        subject.aktive_dienste = list(dict.fromkeys(dienste))   # doppelte raus, Reihenfolge bleibt
        self.subjects.save(subject)
        return subject

    # Dienstverzeichnis
    def register_service(self, name: str, url: str) -> dict:
        """Ein Dienst meldet sich an (Plug-in). Er bekommt sofort alle Fächer; seine eigenen werden übernommen."""
        if not SERVICE_NAME.match(name or "") or name in RESERVED:
            raise InvalidInput("Der Dienstname besteht aus Kleinbuchstaben, Ziffern und Bindestrich (2 bis 31 Zeichen).")
        if not re.match(r"^https?://[^\s/]+", url or ""):
            raise InvalidInput("Die Adresse des Dienstes muss mit http:// oder https:// beginnen.")
        self.gateway.register(name, url.rstrip("/"))
        synced = self.sync().get(name, False)
        return {**next(s for s in self.services_status() if s["name"] == name), "synced": synced}

    def _services_status_live(self) -> list[dict]:
        names = self.gateway.names()

        def info(name: str) -> dict:
            online = self.gateway.online(name)
            m = self.gateway.manifest(name, live=online)
            return {"name": name, "online": online, "label": m.get("label") or name.capitalize(),
                    "panel": m.get("panel"), "fields": m.get("status") or []}
        with ThreadPoolExecutor(max_workers=max(len(names), 1)) as pool:
            return list(pool.map(info, names))

    def _refresh_services_status(self) -> list[dict]:
        try:
            result = self._services_status_live()
        except Exception:
            with self._status_lock:
                self._status_refreshing = False
            raise
        with self._status_lock:
            self._status_cache = (time.monotonic(), result)
            self._status_refreshing = False
        return result

    def services_status(self) -> list[dict]:
        """Welche Dienste laufen (health) und was sie anbieten (manifest). Mit `status_ttl` > 0 wird das Ergebnis
        zwischengespeichert: Ist es älter, kommt sofort der letzte Stand zurück und ein Hintergrund-Thread fragt neu.
        Grund (2026-12-01): Ein angemeldeter, aber nicht vorhandener Dienst (z. B. „vorlesen“) brauchte bei jedem
        Aufruf rund 4 s für die gescheiterte Namensauflösung, und jede Fach-Ansicht wartete darauf."""
        if self.status_ttl <= 0:
            return self._services_status_live()
        with self._status_lock:
            cached = self._status_cache
            if cached is not None and [s["name"] for s in cached[1]] != self.gateway.names():
                cached = None                       # Dienst dazugekommen: neu fragen
            if cached is not None:
                if time.monotonic() - cached[0] > self.status_ttl and not self._status_refreshing:
                    self._status_refreshing = True
                    threading.Thread(target=self._refresh_services_status, daemon=True).start()
                return cached[1]
        return self._refresh_services_status()

    def _adopt(self) -> None:
        """Fächer, die ein Dienst schon hat (z. B. alte Karteikarten), werden Fächer des Kerns: Daten gehen nicht verloren."""
        found = self._fan_out(self.gateway.list_subjects)
        for name in self.gateway.names():
            for item in found.get(name) or []:
                if self.subjects.get(item["id"]) is None:
                    self.subjects.save(Subject(id=item["id"], name=self._free_name(item.get("name") or "Fach")))

    def _free_name(self, name: str) -> str:
        taken = {s.name.casefold() for s in self.subjects.list()}
        candidate, n = name, 1
        while candidate.casefold() in taken:
            n += 1
            candidate = f"{name} ({n})"
        return candidate

    def sync(self) -> dict[str, bool]:
        """Übernimmt vorhandene Fächer der Dienste und meldet alle Fächer allen Diensten.
        Gefahrlos mehrfach aufrufbar, z. B. nach einem Neustart."""
        self._adopt()
        subjects = self.subjects.list()
        return self._fan_out(lambda s: all([self.gateway.put_subject(s, sub.id, sub.name) for sub in subjects]))

    # Übersicht
    def _collect(self, subjects: list[Subject], services: list[dict]) -> dict[str, dict]:
        """Fragt jeden erreichbaren Dienst nach dem Stand jedes Fachs (parallel). Nur Dienste, die laut Manifest
        Kennzahlen melden (`status` nicht leer): die anderen liefern ohnehin `{}`, und so muss der gemeinsame
        Prozess (server/) sie für die Startseite nicht laden."""
        up = [s["name"] for s in services if s["online"] and s.get("fields")]
        jobs = [(sub, s) for sub in subjects for s in up]
        with ThreadPoolExecutor(max_workers=max(min(len(jobs), 24), 1)) as pool:
            results = list(pool.map(lambda job: self.gateway.status(job[1], job[0].id), jobs))
        status = {sub.id: {s["name"]: None for s in services} for sub in subjects}
        for (sub, service), result in zip(jobs, results):
            status[sub.id][service] = result
        return status

    @staticmethod
    def _progress(status: dict, services: list[dict]) -> tuple[int | None, list[dict]]:
        """Gesamtfortschritt eines Fachs: Mittel aller Dienste, die im Status ein `progress` (0 bis 100) melden.
        Neue Dienste zählen automatisch mit, sobald sie `progress` liefern."""
        parts = []
        for s in services:
            st = status.get(s["name"])
            value = st.get("progress") if isinstance(st, dict) else None
            ok = isinstance(value, (int, float)) and not isinstance(value, bool)
            parts.append({"service": s["name"], "label": s["label"], "online": s["online"],
                          "progress": value if ok else None})
        values = [p["progress"] for p in parts if p["progress"] is not None]
        return (int(sum(values) / len(values) + 0.5) if values else None), parts

    @staticmethod
    def _aufgaben_part(subject: Subject, extern: dict[str, int] | None = None) -> tuple[dict, dict]:
        """Umfang des Fachs als eigener Teil des Fortschritts: gewichteter Fortschritt der Aufgaben.
        Hat eine Aufgabe eine Gewichtung (wie die „Anteilige Bewertung“ im Aufgabenblatt), zählt sie entsprechend
        mehr oder weniger; ohne Gewichtung zählt jede Aufgabe gleich viel. Aufgaben „nur zum Lernen“ (`zaehlt` aus)
        und die Teilstände einer Ausarbeitung (Ist gegen Soll) werden berücksichtigt."""
        extern = extern or {}
        total = len(subject.aufgaben)
        done = sum(1 for a in subject.aufgaben if a.erledigt)
        zaehlende = [a for a in subject.aufgaben if a.zaehlt]
        weight = sum(a.gewichtung for a in zaehlende if a.gewichtung)
        if weight:
            progress = max(0, min(100, int(sum(a.gewichtung * a.fortschritt(extern.get(a.id)) for a in zaehlende if a.gewichtung) / weight + 0.5)))
        elif zaehlende:
            progress = int(sum(a.fortschritt(extern.get(a.id)) for a in zaehlende) / len(zaehlende) + 0.5)
        else:
            progress = None
        return ({"service": "aufgaben", "label": "Aufgaben", "online": True, "progress": progress},
                {"count": total, "done": done})

    @staticmethod
    def _fach_status(subject: Subject, progress: int | None) -> str:
        """Fünf Stufen, aus dem Gesamtfortschritt und den Aufgaben hergeleitet – keine eigene Pflege nötig.
        Ist nur noch eine Aufgabe offen, deren Titel „Klausur“ enthält, bekommt das Fach eine eigene Stufe
        dafür (wie im Aufgabenblatt: die Klausur steht meist am Ende, mit eigenem Termin)."""
        offene = [a for a in subject.aufgaben if not a.erledigt]
        klausur_offen = [a for a in offene if a.art == "klausur" or "klausur" in a.titel.casefold()]
        sonst_offen = [a for a in offene if a not in klausur_offen]
        if klausur_offen and not sonst_offen and progress is not None and progress < 100:
            return "klausur_offen"
        if progress is None or progress == 0:
            return "angelegt"
        if progress < 50:
            return "begonnen"
        if progress < 100:
            return "in_arbeit"
        return "abgeschlossen"

    @staticmethod
    def _set_staende(sub: Subject, status: dict) -> dict[str, int]:
        """Fortschritt (0–100) der Aufgaben, deren Stand ein anderer Dienst kennt – aus dem Status, den der Kern ohnehin
        abfragt (kein eigener Aufruf): Orientierungsfragen = Anteil sicher gelernter Karten ihres Karteikarten-Sets,
        Lese-Aufgaben = Stand des verknüpften Lesenachweis-Pensums."""
        status = status or {}
        sets = {s["name"]: s for s in (status.get("karteikarten") or {}).get("sets", [])}
        pensen = {p["id"]: p["percent"] for p in (status.get("lesenachweis") or {}).get("pensen", [])}
        ergebnis = {}
        for a in sub.aufgaben:
            if a.pensum_id:
                ergebnis[a.id] = pensen.get(a.pensum_id, 0)
            elif a.set_name:                      # jede Aufgabe kann an ein Karteikarten-Set geknüpft sein, nicht nur „Orientierungsfragen“
                s = sets.get(a.set_name)
                ergebnis[a.id] = int(100 * s["mastered"] / s["card_count"] + 0.5) if s and s["card_count"] else 0
        return ergebnis

    def _row(self, sub: Subject, status: dict, services: list[dict]) -> dict:
        aufgaben_part, aufgaben_status = self._aufgaben_part(sub, self._set_staende(sub, status))
        _, service_parts = self._progress(status, services)
        parts = [aufgaben_part, *service_parts]
        values = [p["progress"] for p in parts if p["progress"] is not None]
        progress = int(sum(values) / len(values) + 0.5) if values else None
        return {"id": sub.id, "name": sub.name, "status": {**status, "aufgaben": aufgaben_status},
                "progress": progress, "stufe": self._fach_status(sub, progress), "parts": parts}

    def overview(self) -> dict:
        services = self.services_status()
        subjects = self.list_subjects()
        status = self._collect(subjects, services)
        return {"services": services, "subjects": [self._row(sub, status[sub.id], services) for sub in subjects]}

    def subject_overview(self, subject_id: str) -> dict:
        """Stand eines einzelnen Fachs inklusive Gesamtfortschritt."""
        subject = self._subject(subject_id)
        services = self.services_status()
        return self._row(subject, self._collect([subject], services)[subject.id], services)

    # Weiterleitung: die Oberfläche spricht nur mit dem Kern, der Kern mit den Diensten
    def forward(self, service: str, method: str, path: str, query: str, body: bytes,
                content_type: str | None, range_header: str | None = None) -> tuple[int, bytes, str, dict[str, str]]:
        if service not in self.gateway.names():
            raise NotFound(f"Einen Dienst „{service}“ gibt es nicht.")
        return self.gateway.forward(service, method, path, query, body, content_type, range_header)
