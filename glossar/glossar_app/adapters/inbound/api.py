"""Eingehender Adapter: HTTP-API (FastAPI) ruft die Anwendungsfälle auf.
Interaktive Doku: /api/docs  ·  Schema: /api/openapi.json"""
from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from glossar_app.application.services import GlossarService
from glossar_app.domain.errors import InvalidInput, NotFound
from glossar_app.domain.models import GlossarEintrag


class EintragIn(BaseModel):
    wort: str
    transliteration: str = ""
    erklaerung: str = ""
    stellen: list[str] = []
    kategorie: str | None = None   # Schlüssel; beim Ändern None = unverändert, beim Anlegen None = „begriff“


class KategorieIn(BaseModel):
    name: str
    mehrzahl: str = ""


class KategorieSetzenIn(BaseModel):
    kategorie: str


class EinordnenIn(BaseModel):
    """Automatische Einordnung: register_arten {register_id: art}, register_namen [[name, art], …] aus dem
    Register-Dienst (alle Fächer). nur_begriffe: nur Einträge anfassen, die noch „Begriff“ sind."""
    register_arten: dict[str, str] = {}
    register_namen: list[tuple[str, str]] = []
    nur_begriffe: bool = True
    trocken: bool = False


class SubjectIn(BaseModel):
    name: str


class RegisterVerweisIn(BaseModel):
    subject_id: str
    register_id: str
    eintrag_id: str
    art: str = ""   # Art des Registers (personen/orte): setzt die Kategorie, solange der Eintrag „Begriff“ ist


class AehnlichIn(BaseModel):
    name: str
    subject_id: str = ""
    register_id: str = ""
    eintrag_id: str = ""


class AehnlichListe(BaseModel):
    begriffe: list[AehnlichIn]


def eintrag_out(e: GlossarEintrag) -> dict:
    return {"id": e.id, "wort": e.wort, "transliteration": e.transliteration, "erklaerung": e.erklaerung,
            "stellen": [s.stelle for s in e.stellen],
            "register_verweise": [{"id": r.id, "subject_id": r.subject_id, "register_id": r.register_id,
                                    "eintrag_id": r.eintrag_id} for r in e.register_verweise],
            "kategorie": e.kategorie}


def kategorie_out(k) -> dict:
    return {"schluessel": k.schluessel, "name": k.name, "mehrzahl": k.mehrzahl, "eigen": k.eigen}


def create_app(service: GlossarService) -> FastAPI:
    app = FastAPI(title="Glossar", docs_url="/api/docs", openapi_url="/api/openapi.json")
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
        """Fachübergreifend wie bibel/bibliothek/schnelllesen: kein `panel` (eigene Oberfläche als globaler
        Reiter im Kern-Frontend, siehe GlossarView.vue), keine `status`-Kennzahlen je Fach.
        `label` ist jetzt „Lexikon“ (Umbenennung, der Dienst heißt intern weiter `glossar` – Daten/API/
        Verweis-`art` bleiben unverändert, nur die Anzeige wurde allgemeiner: nicht mehr nur griechische
        Wörter, siehe GlossarEintrag/RegisterVerweis)."""
        return {"name": "glossar", "label": "Lexikon", "panel": None, "status": []}

    @api.get("/eintraege")
    def list_eintraege():
        return [eintrag_out(e) for e in service.list_entries()]

    @api.post("/eintraege/aehnlich")
    def aehnlich(body: AehnlichListe):
        """Duplikat-Suche für die Übernahme aus dem Register: je Begriff die Treffer mit Grund und Ähnlichkeit."""
        return [[{"eintrag": eintrag_out(e), "grund": grund, "aehnlichkeit": min(wert, 1.0)}
                 for e, grund, wert in service.aehnliche(b.name, b.subject_id, b.register_id, b.eintrag_id)]
                for b in body.begriffe]

    @api.post("/eintraege", status_code=201)
    def add_eintrag(body: EintragIn):
        return eintrag_out(service.create(body.wort, body.transliteration, body.erklaerung, body.stellen, body.kategorie))

    @api.put("/eintraege/{eintrag_id}")
    def update_eintrag(eintrag_id: str, body: EintragIn):
        return eintrag_out(service.update(eintrag_id, body.wort, body.transliteration, body.erklaerung, body.stellen,
                                          body.kategorie))

    @api.put("/eintraege/{eintrag_id}/kategorie")
    def kategorie_setzen(eintrag_id: str, body: KategorieSetzenIn):
        """Ein Klick: nur die Kategorie umstellen."""
        return eintrag_out(service.kategorie_setzen(eintrag_id, body.kategorie))

    @api.post("/eintraege/einordnen")
    def einordnen(body: EinordnenIn):
        return service.einordnen(body.register_arten, [tuple(n) for n in body.register_namen], body.nur_begriffe,
                                 body.trocken)

    @api.get("/kategorien")
    def kategorien():
        return [kategorie_out(k) for k in service.kategorien()]

    @api.post("/kategorien", status_code=201)
    def kategorie_anlegen(body: KategorieIn):
        return kategorie_out(service.kategorie_anlegen(body.name, body.mehrzahl))

    @api.delete("/kategorien/{schluessel}")
    def kategorie_loeschen(schluessel: str):
        return {"zurueck_zu_begriff": service.kategorie_loeschen(schluessel)}

    @api.delete("/eintraege/{eintrag_id}", status_code=204)
    def delete_eintrag(eintrag_id: str):
        service.delete(eintrag_id)

    @api.post("/eintraege/{eintrag_id}/register-verweise", status_code=201)
    def register_verweis_hinzufuegen(eintrag_id: str, body: RegisterVerweisIn):
        return eintrag_out(service.register_verweis_hinzufuegen(eintrag_id, body.subject_id, body.register_id,
                                                                   body.eintrag_id, body.art))

    @api.delete("/eintraege/{eintrag_id}/register-verweise/{verweis_id}", status_code=204)
    def register_verweis_entfernen(eintrag_id: str, verweis_id: str):
        service.register_verweis_entfernen(eintrag_id, verweis_id)

    # Fach-Vertrag: fachübergreifend, trotzdem die drei Pflicht-Endpunkte als No-ops, damit der Kern beim
    # Abgleich keine Ausnahme braucht (wie bei pdfcreator/aufgabenleser/bibel/bibliothek/schnelllesen).
    @api.put("/subjects/{subject_id}", status_code=204)
    def put_subject(subject_id: str, body: SubjectIn):
        pass

    @api.delete("/subjects/{subject_id}", status_code=204)
    def delete_subject(subject_id: str):
        pass

    @api.get("/subjects/{subject_id}/status")
    def subject_status(subject_id: str):
        return {}

    app.include_router(api)
    return app
