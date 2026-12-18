"""Eingehender Adapter: HTTP-API (FastAPI) ruft die Anwendungsfälle auf.
Interaktive Doku: /api/docs  ·  Schema: /api/openapi.json"""
import threading

from fastapi import APIRouter, FastAPI, Form, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from bibel_app.application.services import BibelService
from bibel_app.domain.bible import BOOKS
from bibel_app.domain.errors import InvalidInput, NotFound
from bibel_app.domain.models import Bibelindex, Verweis


class SeiteIn(BaseModel):
    seite: int | None = None


class SubjectIn(BaseModel):
    name: str


class VerweisIn(BaseModel):
    stelle: str            # kanonische Adresse, z. B. "Joh.3.16" oder "Joh.3.16.5" (Wort 5)
    art: str                # frei, z. B. "register-eintrag", "notiz", "frage" – keine feste Liste
    referenz: str           # eine ID oder Kurzbeschreibung des verweisenden Dings
    titel: str | None = None


def verweis_out(v: Verweis) -> dict:
    return {"id": v.id, "stelle": v.stelle, "art": v.art, "referenz": v.referenz, "titel": v.titel}


def index_out(index: Bibelindex, hat_verse: bool = False, quelle: str = "") -> dict:
    return {"dateiname": index.dateiname, "hat_verse": hat_verse, "quelle": quelle,
            "buecher": [{"index": b.buch_index, "short": BOOKS[b.buch_index].short, "name": BOOKS[b.buch_index].name,
                         "kapitel_gesamt": BOOKS[b.buch_index].chapters, "seite": b.seite, "erkannt": b.erkannt}
                        for b in sorted(index.buchseiten, key=lambda x: x.buch_index)]}


def create_app(service: BibelService) -> FastAPI:
    app = FastAPI(title="Bibel", docs_url="/api/docs", openapi_url="/api/openapi.json")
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
        # Fachübergreifend wie pdfcreator/aufgabenleser: eine einzige, gemeinsame Bibel, kein Fach-Bezug.
        return {"name": "bibel", "label": "Bibel", "panel": None, "status": []}

    @api.get("/index")
    def index():
        return index_out(service.index(), service.hat_verse(), service.quelle_name())

    @api.post("/hochladen", status_code=201)
    async def hochladen(name: str = Form(...), datei: UploadFile = None):
        # Seiten-Erkennung (sofern schon eine Textebene da ist) dauert wenige Sekunden – im Thread-Pool, sonst
        # blockiert das den ganzen Dienst (auch /api/health) solange. Texterkennung (falls nötig) und das
        # Herauslesen der Verse dauern bei einer ganzen Bibel deutlich länger, zu lang für eine Antwort
        # (Proxy-Timeouts) – laufen als eigener, nicht abgewarteter Hintergrund-Thread.
        inhalt = await datei.read()
        ergebnis = await run_in_threadpool(service.hochladen, name, inhalt)
        threading.Thread(target=service.nach_dem_hochladen_im_hintergrund, daemon=True).start()
        return index_out(ergebnis)

    @api.put("/buecher/{buch_index}")
    def seite_setzen(buch_index: int, body: SeiteIn):
        return index_out(service.seite_setzen(buch_index, body.seite))

    @api.get("/datei")
    def datei():
        inhalt = service.datei()
        if inhalt is None:
            raise NotFound("Es ist noch keine Bibel hinterlegt.")
        return Response(content=inhalt, media_type="application/pdf",
                         headers={"Content-Disposition": 'inline; filename="bibel.pdf"'})

    @api.get("/stelle")
    def stelle(text: str):
        return service.stelle(text)

    @api.get("/nachschlagen")
    def nachschlagen(text: str):
        return service.nachschlagen(text)

    @api.get("/kapitel")
    def kapitel(buch: str, nummer: int):
        return service.kapitel(buch, nummer)

    @api.get("/wort")
    def wort(stelle: str):
        return service.wort(stelle)

    @api.get("/suche")
    def suche(wort: str, limit: int | None = None):
        # Immer die ganze Bibel (seit 2026-12-02 ohne Standardgrenze; vorher 20.000 Treffer, dann endete z. B.
        # „e“ mitten im AT). `limit` nur, wenn ein Aufrufer bewusst weniger will.
        return service.suche(wort, limit=max(1, limit) if limit else None)

    @api.get("/pruefliste")
    def pruefliste():
        return service.pruefliste()

    @api.get("/abdeckung")
    def abdeckung():
        return service.abdeckung()

    @api.post("/verweise", status_code=201)
    def verweis_anlegen(body: VerweisIn):
        return verweis_out(service.verweis_anlegen(body.stelle, body.art, body.referenz, body.titel))

    @api.get("/verweise")
    def verweise(stelle: str):
        return [verweis_out(v) for v in service.verweise_zu(stelle)]

    @api.delete("/verweise/{verweis_id}", status_code=204)
    def verweis_loeschen(verweis_id: str):
        service.verweis_loeschen(verweis_id)

    # Fach-Hooks: fachübergreifend, trotzdem die drei Pflicht-Endpunkte, damit der Kern beim Abgleich
    # keine Ausnahme braucht (wie bei pdfcreator/aufgabenleser).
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
