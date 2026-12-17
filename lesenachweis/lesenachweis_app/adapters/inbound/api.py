"""Eingehender Adapter: HTTP-API (FastAPI) ruft die Anwendungsfälle auf.
Interaktive Doku: /api/docs  ·  Schema: /api/openapi.json (auch für übergeordnete Services nutzbar)."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from lesenachweis_app.application.services import ReadingService
from lesenachweis_app.domain.errors import InvalidInput, NotFound
from lesenachweis_app.domain.forecast import Forecast
from lesenachweis_app.domain.nachweis import nachweis_zeilen
from lesenachweis_app.domain.models import ReadingTask


class BuchIn(BaseModel):
    title: str
    total: int
    id: str | None = None       # beim Bearbeiten: das bisherige Buch, damit seine Leseeinträge dranbleiben


class TaskIn(BaseModel):
    subject_id: str
    title: str
    unit: Literal["Seiten", "Kapitel"] = "Seiten"
    total: int | None = None   # weglassen, wenn buecher angegeben ist (Summe wird daraus berechnet)
    passes: int = 1
    start: date | None = None
    deadline: date | None = None
    buecher: list[BuchIn] | None = None


class SkriptIn(BaseModel):
    skript_id: str | None = None      # Datei im Skripte-Dienst, oder null zum Lösen


class TaskUpdateIn(BaseModel):
    title: str
    unit: Literal["Seiten", "Kapitel"] = "Seiten"
    total: int | None = None
    passes: int = 1
    start: date | None = None
    deadline: date | None = None
    buecher: list[BuchIn] | None = None


class EntryIn(BaseModel):
    amount: int
    day: date | None = None   # leer = heute
    note: str = ""
    buch_id: str | None = None   # bei Pensen aus mehreren Büchern: auf welches Buch sich der Eintrag bezieht
    durchlauf: int = 1            # bei mehreren Durchgängen (passes > 1): welcher Durchgang gemeint ist


class SubjectIn(BaseModel):
    name: str


def _round(x: float | None) -> float | None:
    return None if x is None else round(x, 1)


def forecast_out(f: Forecast) -> dict:
    return {"target": f.target, "done": f.done, "remaining": f.remaining, "percent": round(f.percent, 1),
            "days_left": f.days_left, "needed_per_day": _round(f.needed_per_day),
            "pace_per_day": _round(f.pace_per_day), "plan_per_day": _round(f.plan_per_day),
            "projected_finish": f.projected_finish.isoformat() if f.projected_finish else None,
            "status": f.status}


def create_app(service: ReadingService) -> FastAPI:
    app = FastAPI(title="Lesenachweis", docs_url="/api/docs", openapi_url="/api/openapi.json")
    api = APIRouter(prefix="/api")

    def task_out(t: ReadingTask) -> dict:
        entries = sorted(t.entries, key=lambda e: (e.day, e.id), reverse=True)
        aktiv = t.aktiver_durchlauf()
        return {"id": t.id, "subject_id": t.subject_id, "title": t.title, "unit": t.unit,
                "total": t.total, "passes": t.passes, "skript_id": t.skript_id,
                "buecher": [{"id": b.id, "title": b.title, "total": b.total, "done": t.buch_done(b.id)}
                            for b in t.buecher],
                # Je Durchgang (nur bei passes > 1 wirklich mehr als einer): Stand und ob abgeschlossen bzw. der
                # gerade aktive (erste noch nicht fertige). Für die Oberfläche: abgeschlossene oben zusammenfassen,
                # alles nach dem aktiven noch nicht zeigen (siehe Projektnotizen).
                "durchlaeufe": [{"nummer": n, "done": t.durchlauf_done(n), "total": t.total,
                                 "abgeschlossen": t.durchlauf_done(n) >= t.total, "aktiv": n == aktiv}
                                for n in range(1, t.passes + 1)],
                "start": t.start.isoformat() if t.start else None,
                "deadline": t.deadline.isoformat() if t.deadline else None,
                "entries": [{"id": e.id, "day": e.day.isoformat(), "amount": e.amount, "note": e.note,
                             "buch_id": e.buch_id, "durchlauf": e.durchlauf} for e in entries],
                "forecast": forecast_out(service.forecast_for(t)),
                # Zeilen für den Lesenachweis (PDF): bei Kapiteln mit gelesenem Bereich und „N Kapitel“
                "nachweis": nachweis_zeilen(t)}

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
        return {"name": "lesenachweis", "label": "Lesenachweis", "panel": None,
                "status": [{"key": "percent", "label": "% gelesen"}]}

    @api.get("/tasks")
    def list_tasks(subject_id: str | None = None):
        return [task_out(t) for t in service.list_tasks(subject_id)]

    @api.post("/tasks", status_code=201)
    def add_task(body: TaskIn):
        buecher = [b.model_dump() for b in body.buecher] if body.buecher is not None else None
        return task_out(service.add_task(body.subject_id, body.title, body.unit, body.total,
                                         body.passes, body.start, body.deadline, buecher))

    @api.get("/tasks/{task_id}")
    def get_task(task_id: str):
        return task_out(service.get_task(task_id))

    @api.put("/tasks/{task_id}")
    def update_task(task_id: str, body: TaskUpdateIn):
        buecher = [b.model_dump() for b in body.buecher] if body.buecher is not None else None
        return task_out(service.update_task(task_id, body.title, body.unit, body.total,
                                            body.passes, body.start, body.deadline, buecher))

    @api.put("/tasks/{task_id}/skript")
    def set_skript(task_id: str, body: SkriptIn):
        return task_out(service.set_skript(task_id, body.skript_id))

    @api.delete("/tasks/{task_id}", status_code=204)
    def delete_task(task_id: str):
        service.delete_task(task_id)

    @api.post("/tasks/{task_id}/entries", status_code=201)
    def log_reading(task_id: str, body: EntryIn):
        return task_out(service.log_reading(task_id, body.amount, body.day, body.note, body.buch_id, body.durchlauf))

    @api.delete("/tasks/{task_id}/entries/{entry_id}")
    def delete_entry(task_id: str, entry_id: str):
        return task_out(service.delete_entry(task_id, entry_id))

    # Fach-Hooks: so hängt sich dieser Dienst an die zentrale Fächerverwaltung des Kerns.
    @api.put("/subjects/{subject_id}", status_code=204)
    def put_subject(subject_id: str, body: SubjectIn):
        pass  # Fachnamen führt der Kern; dieser Dienst kennt nur die Fach-ID

    @api.delete("/subjects/{subject_id}", status_code=204)
    def delete_subject(subject_id: str):
        service.discard_subject(subject_id)

    @api.get("/subjects/{subject_id}/status")
    def subject_status(subject_id: str):
        return service.subject_status(subject_id)

    app.include_router(api)
    return app
