"""Eingehender Adapter: HTTP-API des Kerns. Die Oberfläche spricht nur hier.
Eigene Wege: /api/subjects, /api/services, /api/registry, /api/sync, /api/overview.
Alles andere: /api/<dienst>/... wird an den Dienst weitergereicht (z. B. /api/karteikarten/decks).
Interaktive Doku: /api/docs"""
import logging
from urllib.parse import parse_qs, quote

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from kern_app.application.anmelde_service import AnmeldeService
from kern_app.application.auth_service import AuthService
from kern_app.application.dienst_zugang import DienstZugang, darf_lesen, finden
from kern_app.application.heikel import ist_heikel
from kern_app.application.services import SubjectService
from kern_app.domain.errors import (AnmeldungAbgelehnt, BestaetigungNoetig, Forbidden, InvalidInput, NotFound, Unauthorized,
                               ZweiterFaktorNoetig)
from kern_app.domain.models import Subject

# uvicorn richtet nur seine eigenen Logger ein: so landen Dienst-Zugriffe sichtbar in `docker compose logs kern`.
log = logging.getLogger("uvicorn.error")

SESSION_COOKIE = "session"
SITZUNG_MAX_AGE = 60 * 60 * 24 * 90   # Cookie 90 Tage, die Sitzung selbst gilt 30 Tage gleitend (sitzungen.db)
# Ohne Anmeldung erreichbar: Gesundheitscheck, Selbstanmeldung der Dienste (interner Docker-Verkehr,
# kommt nicht vom Browser) und die Anmeldung selbst (Authentik bzw. Notzugang).
# /api/registry (Selbstanmeldung der Dienste) ist seit dem gemeinsamen Prozess (server/, 2026-12-17) NICHT mehr offen:
# alle Dienste stehen fest in SERVICES. Offen hätte jeder ohne Anmeldung einen Dienstnamen auf einen fremden Server
# umleiten können.
PUBLIC_PATHS = {"/api/health", "/api/login", "/api/anmelden", "/api/anmelden/rueckruf",
                "/api/anmelden/rueckkanal", "/api/anmelden/info"}


class SubjectIn(BaseModel):
    name: str
    aufgaben: list[str] = []   # Umfang des Fachs, gleich bei der Anlage: Titel der ersten Aufgaben
    se: float | None = None    # Studieneinheiten (alt); Credits = se * 1.5 (neues System)


class SeIn(BaseModel):
    se: float | None = None


class NoteIn(BaseModel):
    note: float | None = None


class AufgabeIn(BaseModel):
    titel: str
    frist: str | None = None
    gewichtung: float | None = None   # anteilige Bewertung in Prozent, wie im Aufgabenblatt
    art: str = "allgemein"
    zaehlt: bool = True               # False = nur zum Lernen, zählt nicht zum Gesamtfortschritt
    notiz: str = ""
    soll: float | None = None
    ist: float | None = None
    einheit: str = ""
    set_name: str = ""                # Orientierungsfragen: Karteikarten-Set dieses Fachs
    formular: str = ""                # Pflichtlektüre: standard | angefragt | skript:<Datei-Id>
    pensum_id: str | None = None      # Lese-Aufgaben: das gleichzeitig angelegte Pensum des Lesenachweis-Diensts


class AufgabeTeilIn(BaseModel):
    """Bearbeiten: nur mitgeschickte Felder ändern sich (null/leer entfernt das Feld)."""
    titel: str | None = None
    art: str | None = None
    frist: str | None = None
    gewichtung: float | None = None
    erledigt: bool | None = None
    zaehlt: bool | None = None
    notiz: str | None = None
    soll: float | None = None
    ist: float | None = None
    einheit: str | None = None
    set_name: str | None = None
    formular: str | None = None


class AufgabeStatusIn(BaseModel):
    erledigt: bool


class AufgabePensumIn(BaseModel):
    pensum_id: str | None = None   # Verknüpfung mit einem Lesenachweis-Pensum, oder null zum Lösen


class AktiveDiensteIn(BaseModel):
    dienste: list[str]


class RegistryIn(BaseModel):
    name: str
    url: str


class LoginIn(BaseModel):
    username: str
    password: str
    code: str | None = None


class CodeIn(BaseModel):
    code: str


class ZweiFaktorAusIn(BaseModel):
    password: str
    code: str = ""


class PasswordIn(BaseModel):
    old_password: str
    new_password: str


class AccountIn(BaseModel):
    username: str
    password: str
    is_admin: bool = False


class ProfileIn(BaseModel):
    vorname: str = ""
    nachname: str = ""
    gemeinde: str = ""


class AdminStatusIn(BaseModel):
    is_admin: bool


def qr_svg(text: str) -> str:
    import segno   # erst hier geladen: nur für die 2FA-Einrichtung nötig
    return segno.make(text, error="m").svg_inline(scale=5, border=2, dark="#0f172a", light="#ffffff")


def account_out(account) -> dict:
    return {"username": account.username, "is_admin": account.is_admin, "vorname": account.vorname,
            "authentik": bool(account.oidc_sub),
            "nachname": account.nachname, "gemeinde": account.gemeinde,
            "muss_passwort_aendern": account.muss_passwort_aendern,
            "zwei_faktor": bool(account.totp_geheimnis), "notfallcodes_uebrig": len(account.notfallcodes)}


def subject_out(s: Subject, synced: dict[str, bool] | None = None) -> dict:
    out = {"id": s.id, "name": s.name, "se": s.se, "credits": round(s.se * 1.5, 2) if s.se is not None else None,
           "note": s.note,
           "aufgaben": [{"id": a.id, "titel": a.titel, "frist": a.frist, "gewichtung": a.gewichtung,
                         "erledigt": a.erledigt, "pensum_id": a.pensum_id, "art": a.art, "zaehlt": a.zaehlt,
                         "notiz": a.notiz, "soll": a.soll, "ist": a.ist, "einheit": a.einheit, "set_name": a.set_name, "formular": a.formular,
                         "fortschritt": a.fortschritt()} for a in s.aufgaben],
           "aktive_dienste": s.aktive_dienste}
    if synced is not None:
        out["synced"] = synced   # welcher Dienst das Fach übernommen hat (false = nicht erreichbar, später /api/sync)
    return out


def create_app(service: SubjectService, auth: AuthService, anmeldung: AnmeldeService | None = None,
               notzugang: bool = True, dienst_zugaenge: list[DienstZugang] | None = None) -> FastAPI:
    """notzugang: eigene Anmeldung mit Passwort + Code (POST /api/login). Mit Authentik nur im Notfall an.
    dienst_zugaenge: Bearer-Tokens für Maschinen, nur lesen (application/dienst_zugang.py). Leer = aus."""
    app = FastAPI(title="Bibelschule (Kern)", docs_url="/api/docs", openapi_url="/api/openapi.json")
    api = APIRouter(prefix="/api")

    def _pruefen(request: Request) -> JSONResponse | None:
        token = request.cookies.get(SESSION_COOKIE)
        sitzung = auth.sessions.get(token) if token else None
        if sitzung is None or (anmeldung and not anmeldung.lebenszeichen(token, sitzung)) \
                or auth.current_account(token) is None:
            return JSONResponse({"detail": "Bitte anmelden."}, status_code=401)
        if anmeldung and ist_heikel(request.method, request.url.path) and not anmeldung.ist_frisch(sitzung):
            return JSONResponse({"detail": "Bitte bestätige diese Aktion noch einmal mit Passkey oder Code.",
                                 "bestaetigen": True}, status_code=403)
        return None

    def _dienst_pruefen(request: Request) -> JSONResponse | None:
        """Bearer-Token statt Sitzung: nur GET auf /api/<dienst>/… und /api/openapi.json, sonst 403."""
        token = request.headers.get("authorization", "")[7:].strip()
        zugang = finden(dienst_zugaenge, token) if token else None
        if zugang is None or auth.accounts.get_by_username(zugang.konto) is None:
            log.warning("Dienst-Zugang abgelehnt (Token unbekannt): %s %s", request.method, request.url.path)
            return JSONResponse({"detail": "Dienst-Zugang ungültig."}, status_code=401)
        if not darf_lesen(request.method, request.url.path, set(service.gateway.names())):
            log.warning("Dienst-Zugang %s: verboten %s %s", zugang.name, request.method, request.url.path)
            return JSONResponse({"detail": "Dienst-Zugang: nur lesen (GET auf /api/<dienst>/…)."}, status_code=403)
        log.info("Dienst-Zugang %s (Konto %s): %s %s", zugang.name, zugang.konto, request.method, request.url.path)
        return None

    @app.middleware("http")
    async def require_login(request: Request, call_next):
        """Alles außer PUBLIC_PATHS braucht eine gültige Sitzung (Cookie). Schützt damit auch jeden weitergereichten
        Dienst (/api/<dienst>/…), da die Oberfläche nur über den Kern spricht. Heikle Aktionen (application/heikel.py)
        brauchen zusätzlich eine frische Anmeldung. Einmal am Tag fragt der Kern Authentik (Lebenszeichen)."""
        if request.url.path not in PUBLIC_PATHS:
            bearer = request.headers.get("authorization", "")[:7].lower() == "bearer "
            pruefen = _dienst_pruefen if bearer and dienst_zugaenge else _pruefen
            antwort = await run_in_threadpool(pruefen, request)
            if antwort is not None:
                return antwort
        return await call_next(request)

    def _cookie(response: Response, token: str, basis: str) -> None:
        response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", path="/", max_age=SITZUNG_MAX_AGE,
                            secure=basis.startswith("https://"))

    def _basis(request: Request) -> str:
        return anmeldung.basis_fuer(request.headers.get("host"))

    @app.exception_handler(AnmeldungAbgelehnt)
    async def _abgelehnt(_, e):
        return JSONResponse({"detail": str(e)}, status_code=401)

    @app.exception_handler(BestaetigungNoetig)
    async def _bestaetigen(_, e):
        return JSONResponse({"detail": str(e), "bestaetigen": True}, status_code=403)

    # --- Anmeldung über Authentik --------------------------------------------------------------------------
    @api.get("/anmelden/info")
    def anmelden_info():
        return {"authentik": bool(anmeldung and anmeldung.eingerichtet), "notzugang": notzugang}

    @api.get("/anmelden")
    def anmelden(request: Request, ziel: str = "/"):
        if not (anmeldung and anmeldung.eingerichtet):
            return RedirectResponse("/?anmeldefehler=" + quote("Anmeldung über Authentik ist nicht eingerichtet."), 303)
        return RedirectResponse(anmeldung.beginnen(_basis(request), ziel), 303)

    @api.get("/anmelden/rueckruf")
    def anmelden_rueckruf(request: Request, state: str = "", code: str = "", error: str = ""):
        try:
            if not (anmeldung and anmeldung.eingerichtet):
                raise AnmeldungAbgelehnt("Anmeldung über Authentik ist nicht eingerichtet.")
            if error or not code:
                raise AnmeldungAbgelehnt("Die Anmeldung wurde abgebrochen.")
            token, ziel = anmeldung.rueckruf(state, code)
        except AnmeldungAbgelehnt as e:
            return RedirectResponse("/?anmeldefehler=" + quote(str(e)), 303)
        antwort = RedirectResponse(ziel, 303)
        _cookie(antwort, token, _basis(request))
        return antwort

    @api.get("/anmelden/bestaetigen")
    def anmelden_bestaetigen(request: Request, ziel: str = "/"):
        """Heikle Aktion: Authentik fragt neu (Passkey oder Passwort + Code), danach zurück zu `ziel`."""
        if not (anmeldung and anmeldung.eingerichtet):
            return RedirectResponse(ziel if ziel.startswith("/") and not ziel.startswith("//") else "/", 303)
        return RedirectResponse(anmeldung.beginnen(_basis(request), ziel, bestaetigen=True,
                                                   bisher=request.cookies.get(SESSION_COOKIE)), 303)

    @api.get("/anmelden/frisch")
    def anmelden_frisch_status(request: Request):
        token = request.cookies.get(SESSION_COOKIE)
        return {"frisch": not anmeldung or anmeldung.ist_frisch(auth.sessions.get(token))}

    @api.post("/anmelden/frisch", status_code=204)
    def anmelden_frisch():
        """Heikel (heikel.py): kommt nur durch, wenn die Anmeldung frisch ist, sonst 403 bestaetigen."""

    @api.post("/anmelden/rueckkanal")
    async def anmelden_rueckkanal(request: Request):
        """OIDC Back-Channel-Logout von Authentik (Formularfeld logout_token)."""
        felder = parse_qs((await request.body()).decode("utf-8", "replace"))
        logout_token = (felder.get("logout_token") or [""])[0]
        if not (anmeldung and anmeldung.eingerichtet) or not logout_token:
            return JSONResponse({"detail": "logout_token fehlt"}, status_code=400)
        try:
            anzahl = await run_in_threadpool(anmeldung.rueckkanal, logout_token)
        except AnmeldungAbgelehnt as e:
            return JSONResponse({"detail": str(e)}, status_code=400)
        return {"beendet": anzahl}

    @app.exception_handler(NotFound)
    async def _not_found(_, e):
        return JSONResponse({"detail": str(e)}, status_code=404)

    @app.exception_handler(InvalidInput)
    async def _invalid(_, e):
        return JSONResponse({"detail": str(e)}, status_code=422)

    @app.exception_handler(Unauthorized)
    async def _unauthorized(_, e):
        # zweiter_faktor: Passwort war richtig, die Oberfläche soll jetzt nach dem App-Code fragen
        return JSONResponse({"detail": str(e), "zweiter_faktor": isinstance(e, ZweiterFaktorNoetig)}, status_code=401)

    @app.exception_handler(Forbidden)
    async def _forbidden(_, e):
        return JSONResponse({"detail": str(e)}, status_code=403)

    @api.get("/health")
    def health():
        return {"status": "ok"}

    @api.post("/login")
    def login(body: LoginIn, request: Request, response: Response):
        """Notzugang: eigene Anmeldung mit Passwort + Code, nur mit NOTZUGANG=an (sonst Authentik)."""
        if not notzugang:
            raise Forbidden("Die Anmeldung läuft über Authentik.")
        token = auth.login(body.username, body.password, body.code)
        response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", path="/", max_age=SITZUNG_MAX_AGE)
        return account_out(auth.current_account(token))

    @api.post("/logout", status_code=204)
    def logout(request: Request, response: Response):
        token = request.cookies.get(SESSION_COOKIE)
        if token:
            auth.logout(token)
        response.delete_cookie(SESSION_COOKIE, path="/")

    @api.get("/me")
    def me(request: Request):
        return {**account_out(auth.current_account(request.cookies.get(SESSION_COOKIE))),
                "konto_url": anmeldung.konto_url() if anmeldung else None}

    @api.put("/me/password", status_code=204)
    def change_password(request: Request, body: PasswordIn):
        account = auth.current_account(request.cookies.get(SESSION_COOKIE))
        auth.change_password(account.id, body.old_password, body.new_password)

    @api.put("/me")
    def update_profile(request: Request, body: ProfileIn):
        """Vorname/Nachname/Gemeinde fürs eigene Profil – u. a. Vorbelegung beim Lesenachweis-PDF-Export."""
        account = auth.current_account(request.cookies.get(SESSION_COOKIE))
        return account_out(auth.update_profile(account.id, body.vorname, body.nachname, body.gemeinde))

    @api.post("/me/zwei-faktor/beginnen")
    def zwei_faktor_beginnen(request: Request):
        """Neues Geheimnis + QR-Code (SVG) für die Authenticator-App; aktiv erst nach /bestaetigen."""
        account = auth.current_account(request.cookies.get(SESSION_COOKIE))
        daten = auth.zwei_faktor_beginnen(account.id)
        return {**daten, "qr_svg": qr_svg(daten["adresse"])}

    @api.post("/me/zwei-faktor/bestaetigen")
    def zwei_faktor_bestaetigen(request: Request, body: CodeIn):
        """Schaltet 2FA ein; die Antwort zeigt die Notfall-Codes EINMAL."""
        account = auth.current_account(request.cookies.get(SESSION_COOKIE))
        return {"notfallcodes": auth.zwei_faktor_bestaetigen(account.id, body.code)}

    @api.post("/me/zwei-faktor/aus", status_code=204)
    def zwei_faktor_aus(request: Request, body: ZweiFaktorAusIn):
        account = auth.current_account(request.cookies.get(SESSION_COOKIE))
        auth.zwei_faktor_abschalten(account.id, body.password, body.code)

    @api.post("/accounts/{username}/zwei-faktor-zuruecksetzen", status_code=204)
    def zwei_faktor_zuruecksetzen(request: Request, username: str):
        _require_admin(request)
        auth.zwei_faktor_zuruecksetzen(username)

    def _require_admin(request: Request):
        account = auth.current_account(request.cookies.get(SESSION_COOKIE))
        if not account.is_admin:
            raise Forbidden("Nur Admins dürfen das.")

    @api.get("/accounts")
    def list_accounts(request: Request):
        """Nur Admins; nie der Passwort-Hash."""
        _require_admin(request)
        return [{"username": a.username, "is_admin": a.is_admin, "muss_passwort_aendern": a.muss_passwort_aendern,
                 "zwei_faktor": bool(a.totp_geheimnis)}
                for a in auth.list_accounts()]

    @api.post("/accounts", status_code=201)
    def create_account(request: Request, body: AccountIn):
        """Nur Admins dürfen neue Konten (auch neue Admins) anlegen; keine Selbstregistrierung."""
        _require_admin(request)
        account = auth.create_account(body.username, body.password, body.is_admin)
        return {"username": account.username, "is_admin": account.is_admin}

    @api.put("/accounts/{username}/admin")
    def set_account_admin(request: Request, username: str, body: AdminStatusIn):
        """Admin-Recht nachträglich geben/entziehen (wie bei der Finanzapp) – der letzte Admin kann es sich
        nicht selbst nehmen, das prüft der Anwendungsfall."""
        _require_admin(request)
        account = auth.set_is_admin(username, body.is_admin)
        return {"username": account.username, "is_admin": account.is_admin}

    @api.post("/accounts/{username}/reset-password")
    def reset_account_password(request: Request, username: str):
        """Setzt ein zufälliges, temporäres Passwort und meldet das Konto überall ab; es muss sich beim
        nächsten Anmelden selbst ein neues Passwort wählen. Die Antwort zeigt das temporäre Passwort EINMAL –
        der Admin muss es dem Benutzer auf einem anderen Weg mitteilen (z. B. mündlich)."""
        _require_admin(request)
        temp_password = auth.reset_password(username)
        return {"temporaeres_passwort": temp_password}

    @api.get("/subjects")
    def list_subjects():
        return [subject_out(s) for s in service.list_subjects()]

    @api.post("/subjects", status_code=201)
    def create_subject(body: SubjectIn):
        return subject_out(*service.create_subject(body.name, body.aufgaben, body.se))

    @api.get("/subjects/{subject_id}")
    def get_subject(subject_id: str):
        return subject_out(service.get_subject(subject_id))

    @api.get("/subjects/{subject_id}/overview")
    def subject_overview(subject_id: str):
        """Stand eines Fachs: Status je Dienst, Gesamtfortschritt (progress) und seine Teile (parts)."""
        return service.subject_overview(subject_id)

    @api.put("/subjects/{subject_id}")
    def rename_subject(subject_id: str, body: SubjectIn):
        return subject_out(*service.rename_subject(subject_id, body.name))

    @api.delete("/subjects/{subject_id}", status_code=204)
    def delete_subject(subject_id: str):
        service.delete_subject(subject_id)

    @api.post("/subjects/{subject_id}/aufgaben", status_code=201)
    def add_aufgabe(subject_id: str, body: AufgabeIn):
        return subject_out(service.add_aufgabe(subject_id, body.titel, body.frist, body.gewichtung, body.art, body.zaehlt,
                                               body.notiz, body.soll, body.ist, body.einheit, body.set_name, body.formular, body.pensum_id))

    @api.patch("/subjects/{subject_id}/aufgaben/{aufgabe_id}")
    def update_aufgabe(subject_id: str, aufgabe_id: str, body: AufgabeTeilIn):
        # nur Felder ändern, die wirklich mitgeschickt wurden (null heißt „entfernen“, nicht „nicht angegeben“)
        felder = {name: getattr(body, name) for name in body.model_fields_set}
        return subject_out(service.update_aufgabe(subject_id, aufgabe_id, **felder))

    @api.put("/subjects/{subject_id}/aufgaben/{aufgabe_id}")
    def set_aufgabe_erledigt(subject_id: str, aufgabe_id: str, body: AufgabeStatusIn):
        return subject_out(service.set_aufgabe_erledigt(subject_id, aufgabe_id, body.erledigt))

    @api.delete("/subjects/{subject_id}/aufgaben/{aufgabe_id}", status_code=204)
    def delete_aufgabe(subject_id: str, aufgabe_id: str):
        service.delete_aufgabe(subject_id, aufgabe_id)

    @api.put("/subjects/{subject_id}/aufgaben/{aufgabe_id}/pensum")
    def set_aufgabe_pensum(subject_id: str, aufgabe_id: str, body: AufgabePensumIn):
        return subject_out(service.set_aufgabe_pensum(subject_id, aufgabe_id, body.pensum_id))

    @api.put("/subjects/{subject_id}/dienste")
    def set_aktive_dienste(subject_id: str, body: AktiveDiensteIn):
        """Welche optionalen Dienste (Register/Karteikarten/Bibelverse/Skripte) für dieses Fach eingeblendet
        sind – steuert sowohl den Reiter in der Fach-Seite als auch die Kachel in der Übersicht."""
        return subject_out(service.set_aktive_dienste(subject_id, body.dienste))

    @api.put("/subjects/{subject_id}/se")
    def set_se(subject_id: str, body: SeIn):
        return subject_out(service.set_se(subject_id, body.se))

    @api.put("/subjects/{subject_id}/note")
    def set_note(subject_id: str, body: NoteIn):
        return subject_out(service.set_note(subject_id, body.note))

    @api.get("/noten")
    def notenuebersicht():
        """Allgemeine Auswertung: Notendurchschnitt (gewichtet nach SE) über alle benoteten Fächer."""
        return service.notenuebersicht()

    @api.get("/services")
    def services():
        return service.services_status()

    @api.post("/registry", status_code=201)
    def register_service(body: RegistryIn):
        """Ein neuer Dienst meldet sich hier an: {name, url}. Er bekommt sofort alle Fächer (Antwort: synced)."""
        return service.register_service(body.name, body.url)

    @api.post("/sync")
    def sync():
        return service.sync()

    @api.get("/overview")
    def overview():
        return service.overview()

    @api.api_route("/{service_name}/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   include_in_schema=False)
    async def proxy(service_name: str, path: str, request: Request):
        body = await request.body()
        status, content, content_type, extra = await run_in_threadpool(
            service.forward, service_name, request.method, path, request.url.query, body,
            request.headers.get("content-type"), request.headers.get("range"))
        return Response(content=content, status_code=status, media_type=content_type, headers=extra)

    app.include_router(api)
    return app
