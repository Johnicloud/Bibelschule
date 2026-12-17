"""Eingehender Adapter: HTTP-API (FastAPI) ruft die Anwendungsfälle auf.
Interaktive Doku: /api/docs  ·  Schema: /api/openapi.json (auch für übergeordnete Services nutzbar)."""
from typing import Literal

from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from register_app.adapters.inbound.exports import entries_table, passages_table, to_csv, to_text
from register_app.application.services import RegisterService
from register_app.application.beziehungen import BeziehungenService
from register_app.application.steckbrief import SteckbriefService
from register_app.domain.bible import BOOKS, BibleRef
from register_app.domain.errors import InvalidInput, NotFound
from register_app.domain.models import FeldDefinition, Gruppe, Register, RegisterEntry


class RegisterIn(BaseModel):
    subject_id: str
    name: str
    art: str | None = None   # personen | orte | allgemein; ohne Angabe aus dem Namen erraten


class RegisterRename(BaseModel):
    name: str
    art: str | None = None


class FeldIn(BaseModel):
    subject_id: str
    name: str
    typ: str
    geltung: str = "alle"
    gruppe_id: str = ""
    eintrag_id: str = ""
    optionen: list[str] = Field(default_factory=list)
    mehrfach: bool = False
    bereich: str = "personen"   # personen (Steckbrief) oder orte (Ortsbeschreibung)


class FeldUpdate(BaseModel):
    name: str | None = None
    optionen: list[str] | None = None
    mehrfach: bool | None = None
    ausgeblendet: bool | None = None
    geltung: str | None = None
    gruppe_id: str = ""
    eintrag_id: str = ""


class ReihenfolgeIn(BaseModel):
    subject_id: str
    ids: list[str]


class GruppeIn(BaseModel):
    subject_id: str
    name: str
    bereich: str = "personen"


class GruppeRename(BaseModel):
    name: str


class WerteIn(BaseModel):
    werte: dict[str, Any] = Field(default_factory=dict)


class GruppenIn(BaseModel):
    gruppen: list[str] = Field(default_factory=list)


class IdsIn(BaseModel):
    ids: list[str]


class BeziehungIn(BaseModel):
    person_id: str              # aus deren Sicht eingetragen wird
    art_id: str
    seite: str = "a"            # Seite der anderen Person (Eltern/Kinder: a = Vater/Mutter, b = Sohn/Tochter)
    andere_id: str = ""
    neue_person: str = ""       # ohne andere_id: Person mit diesem Namen anlegen
    geschlecht: str = ""        # der anderen Person, wenn aus der Bezeichnung bekannt (Ehefrau -> w)
    stellen: str | list[str] = ""
    notiz: str = ""


class ArtIn(BaseModel):
    subject_id: str
    rolle_a: str
    rolle_b: str = ""
    gegenseitig: bool = False
    name: str = ""


class GeschlechtIn(BaseModel):
    geschlecht: str = ""


class EntryIn(BaseModel):
    register_id: str
    name: str
    refs: list[str] = Field(default_factory=list)   # z. B. ["1Mo 12,1-3", "Hebr 11,8"] oder "Joh 3,16; Joh 4,5"
    lat: float | None = None   # Koordinaten, von Hand eingetragen; optional, nur im Ortsregister
    lon: float | None = None


class LocationIn(BaseModel):
    lat: float | None = None
    lon: float | None = None


class EntryUpdate(BaseModel):
    name: str
    refs: list[str] = Field(default_factory=list)


class SubjectIn(BaseModel):
    name: str


def ref_out(r: BibleRef) -> dict:
    return {"text": r.format(), "book": r.book, "book_name": BOOKS[r.book].name, "chapter": r.chapter,
            "verse": r.verse, "chapter_end": r.chapter_end, "verse_end": r.verse_end}


def register_out(r: Register, count: int) -> dict:
    return {"id": r.id, "subject_id": r.subject_id, "name": r.name, "art": r.art, "entry_count": count}


def entry_out(e: RegisterEntry, beziehungen: dict[str, int] | None = None) -> dict:
    return {"id": e.id, "subject_id": e.subject_id, "register_id": e.register_id, "name": e.name,
            "lat": e.lat, "lon": e.lon, "refs": [ref_out(r) for r in e.refs], "gruppen": e.gruppen,
            "steckbrief_anzahl": len(e.steckbrief), "geschlecht": e.geschlecht,
            "beziehungen_anzahl": (beziehungen or {}).get(e.id, 0)}


def art_out(a) -> dict:
    return {"id": a.id, "subject_id": a.subject_id, "name": a.name, "gegenseitig": a.gegenseitig,
            "standard": a.standard, "position": a.position,
            "rolle_a": a.rolle_a.__dict__, "rolle_b": a.rolle_b.__dict__}


def feld_out(f: FeldDefinition, werte_anzahl: int | None = None) -> dict:
    out = {"id": f.id, "subject_id": f.subject_id, "name": f.name, "typ": f.typ, "geltung": f.geltung,
           "gruppe_id": f.gruppe_id, "eintrag_id": f.eintrag_id, "optionen": f.optionen, "mehrfach": f.mehrfach,
           "position": f.position, "ausgeblendet": f.ausgeblendet, "standard": f.standard, "bereich": f.bereich}
    if werte_anzahl is not None:
        out["werte_anzahl"] = werte_anzahl
    return out


def gruppe_out(g: Gruppe, anzahl: int = 0) -> dict:
    return {"id": g.id, "subject_id": g.subject_id, "name": g.name, "bereich": g.bereich, "anzahl": anzahl}


def steckbrief_out(s: dict) -> dict:
    e = s["entry"]
    return {"entry": entry_out(e), "bereich": s["bereich"], "gruppen": e.gruppen, "verborgen": s["verborgen"],
            "felder": [{**feld_out(f), "wert": w} for f, w in s["felder"]]}


def create_app(service: RegisterService, steckbrief: SteckbriefService, beziehungen: BeziehungenService) -> FastAPI:
    app = FastAPI(title="Register", docs_url="/api/docs", openapi_url="/api/openapi.json")
    api = APIRouter(prefix="/api")

    @app.exception_handler(NotFound)
    async def _not_found(_, e):
        return JSONResponse({"detail": str(e)}, status_code=404)

    @app.exception_handler(InvalidInput)
    async def _invalid(_, e):
        return JSONResponse({"detail": str(e)}, status_code=422)

    @api.get("/health")
    def health():
        return {"status": "ok"}

    @api.get("/manifest")
    def manifest():
        """Steckbrief für den Kern: so zeigt die Oberfläche diesen Dienst an."""
        return {"name": "register", "label": "Register", "panel": None,
                "status": [{"key": "registers", "label": "Register"}, {"key": "entries", "label": "Einträge"}]}

    @api.get("/books")
    def books():
        return [{"index": b.index, "short": b.short, "name": b.name} for b in BOOKS]

    @api.get("/registers")
    def list_registers(subject_id: str):
        return [register_out(r, n) for r, n in service.list_registers(subject_id)]

    @api.post("/registers", status_code=201)
    def create_register(body: RegisterIn):
        return register_out(service.create_register(body.subject_id, body.name, body.art), 0)

    @api.put("/registers/{register_id}")
    def rename_register(register_id: str, body: RegisterRename):
        r = service.rename_register(register_id, body.name, body.art)
        return register_out(r, len(service.list_entries(register_id=r.id)))

    @api.delete("/registers/{register_id}", status_code=204)
    def delete_register(register_id: str):
        service.delete_register(register_id)

    @api.get("/entries")
    def list_entries(subject_id: str | None = None, register_id: str | None = None,
                     sort: Literal["name", "bibel"] = "name"):
        anzahl = beziehungen.anzahl_je_person(subject_id)
        return [entry_out(e, anzahl) for e in service.list_entries(subject_id, register_id, sort)]

    @api.post("/entries", status_code=201)
    def add_entry(body: EntryIn):
        return entry_out(service.add_entry(body.register_id, body.name, body.refs, body.lat, body.lon))

    @api.put("/entries/{entry_id}")
    def update_entry(entry_id: str, body: EntryUpdate):
        return entry_out(service.update_entry(entry_id, body.name, body.refs))

    @api.delete("/entries/{entry_id}", status_code=204)
    def delete_entry(entry_id: str):
        entry = service.delete_entry(entry_id)
        steckbrief.entry_deleted(entry)
        beziehungen.person_geloescht(entry)

    @api.put("/entries/{entry_id}/location")
    def set_location(entry_id: str, body: LocationIn):
        return entry_out(service.set_location(entry_id, body.lat, body.lon))

    # Steckbrief (Personenregister), Modell siehe STECKBRIEF.md
    @api.get("/steckbrief/felder")
    def felder(subject_id: str, bereich: str = "personen"):
        return [feld_out(f, n) for f, n in steckbrief.felder(subject_id, bereich)]

    @api.post("/steckbrief/felder", status_code=201)
    def create_feld(body: FeldIn):
        return feld_out(steckbrief.create_feld(**body.model_dump()), 0)

    @api.put("/steckbrief/felder/{feld_id}")
    def update_feld(feld_id: str, body: FeldUpdate):
        return feld_out(steckbrief.update_feld(feld_id, **body.model_dump()))

    @api.delete("/steckbrief/felder/{feld_id}")
    def delete_feld(feld_id: str, bestaetigt: bool = False):
        return {"geloeschte_werte": steckbrief.delete_feld(feld_id, bestaetigt)}

    @api.put("/steckbrief/reihenfolge", status_code=204)
    def reihenfolge(body: ReihenfolgeIn):
        steckbrief.reihenfolge(body.subject_id, body.ids)

    @api.get("/steckbrief/gruppen")
    def gruppen(subject_id: str, bereich: str = "personen"):
        return [gruppe_out(g, n) for g, n in steckbrief.gruppen(subject_id, bereich)]

    @api.post("/steckbrief/gruppen", status_code=201)
    def create_gruppe(body: GruppeIn):
        return gruppe_out(steckbrief.create_gruppe(body.subject_id, body.name, body.bereich))

    @api.put("/steckbrief/gruppen/{gruppe_id}")
    def rename_gruppe(gruppe_id: str, body: GruppeRename):
        return gruppe_out(steckbrief.rename_gruppe(gruppe_id, body.name))

    @api.delete("/steckbrief/gruppen/{gruppe_id}", status_code=204)
    def delete_gruppe(gruppe_id: str):
        steckbrief.delete_gruppe(gruppe_id)

    @api.get("/entries/{entry_id}/steckbrief")
    def get_steckbrief(entry_id: str):
        return steckbrief_out(steckbrief.steckbrief(entry_id))

    @api.put("/entries/{entry_id}/steckbrief")
    def set_steckbrief(entry_id: str, body: WerteIn):
        return steckbrief_out(steckbrief.set_werte(entry_id, body.werte))

    @api.put("/entries/{entry_id}/gruppen")
    def set_gruppen(entry_id: str, body: GruppenIn):
        steckbrief.set_gruppen(entry_id, body.gruppen)
        return steckbrief_out(steckbrief.steckbrief(entry_id))

    # Beziehungen zwischen Personen, Modell siehe BEZIEHUNGEN.md
    @api.get("/beziehungsarten")
    def arten(subject_id: str):
        return [art_out(a) for a in beziehungen.arten(subject_id)]

    @api.post("/beziehungsarten", status_code=201)
    def create_art(body: ArtIn):
        return art_out(beziehungen.create_art(**body.model_dump()))

    @api.delete("/beziehungsarten/{art_id}")
    def delete_art(art_id: str, bestaetigt: bool = False):
        return {"geloeschte_beziehungen": beziehungen.delete_art(art_id, bestaetigt)}

    @api.get("/entries/{entry_id}/beziehungen")
    def get_beziehungen(entry_id: str):
        return beziehungen.fuer_person(entry_id)

    @api.post("/beziehungen", status_code=201)
    def create_beziehung(body: BeziehungIn):
        b = beziehungen.anlegen(**body.model_dump())
        return beziehungen.fuer_person(body.person_id) | {"neu_id": b.id}

    @api.put("/beziehungen/{beziehung_id}")
    def update_beziehung(beziehung_id: str, body: BeziehungIn):
        beziehungen.aendern(beziehung_id, **body.model_dump())
        return beziehungen.fuer_person(body.person_id)

    @api.delete("/beziehungen/{beziehung_id}", status_code=204)
    def delete_beziehung(beziehung_id: str):
        beziehungen.loeschen(beziehung_id)

    @api.put("/entries/{entry_id}/geschlecht")
    def set_geschlecht(entry_id: str, body: GeschlechtIn):
        beziehungen.set_geschlecht(entry_id, body.geschlecht)
        return beziehungen.fuer_person(entry_id)

    @api.get("/beziehungen")
    def alle_beziehungen(subject_id: str):
        """Je Person ein Text wie „Ehefrau: Sara; Kinder: Isaak, Ismael“ (für Export und Liste)."""
        return beziehungen.texte(subject_id)

    @api.post("/lexikon-vorschlaege")
    def lexikon_vorschlaege(body: IdsIn):
        return [steckbrief.lexikon_vorschlag(i) for i in body.ids]

    @api.get("/passages")
    def passages(subject_id: str | None = None, register_id: str | None = None):
        return [{**ref_out(ref), "entries": [{"id": e.id, "register_id": e.register_id, "name": e.name} for e in entries]}
                for ref, entries in service.by_passage(subject_id, register_id)]

    @api.get("/export")
    def export(subject_id: str | None = None, register_id: str | None = None,
               sort: Literal["name", "bibel", "stellen"] = "name", format: Literal["csv", "txt"] = "csv",
               mit_beziehungen: bool = False):
        """Liste zum Herunterladen. sort=stellen ergibt das Bibelstellenregister (Stelle -> Einträge)."""
        names = service.register_names()
        if sort == "stellen":
            header, rows = passages_table(service.by_passage(subject_id, register_id), names)
        else:
            eintraege = service.list_entries(subject_id, register_id, sort)
            header, rows = entries_table(eintraege, names, mit_register=register_id is None)
            if mit_beziehungen:   # optionale Spalte: Beziehungen der Personen
                texte = {}
                for sid in {e.subject_id for e in eintraege}:
                    texte |= beziehungen.texte(sid)
                header = header + ["Beziehungen"]
                rows = [r + [texte.get(e.id, "")] for r, e in zip(rows, eintraege)]
        if format == "csv":
            body = to_csv(header, rows).encode("utf-8-sig")   # mit BOM, damit Excel Umlaute richtig liest
            media = "text/csv; charset=utf-8"
        else:
            body, media = to_text(rows).encode("utf-8"), "text/plain; charset=utf-8"
        return Response(body, media_type=media,
                        headers={"Content-Disposition": f'attachment; filename="register-{sort}.{format}"'})

    # Fach-Hooks: so hängt sich dieser Dienst an die zentrale Fächerverwaltung des Kerns.
    @api.put("/subjects/{subject_id}", status_code=204)
    def put_subject(subject_id: str, body: SubjectIn):
        pass  # Fachnamen führt der Kern; dieser Dienst kennt nur die Fach-ID

    @api.delete("/subjects/{subject_id}", status_code=204)
    def delete_subject(subject_id: str):
        service.discard_subject(subject_id)
        steckbrief.discard_subject(subject_id)
        beziehungen.discard_subject(subject_id)

    @api.get("/subjects/{subject_id}/status")
    def subject_status(subject_id: str):
        return service.subject_status(subject_id)

    app.include_router(api)
    return app
