"""Lädt einen Dienst erst, wenn er gebraucht wird (Lazy-Mount).

Bis zum ersten echten Aufruf kostet ein Dienst keinen Speicher. Die Fragen, die der Kern ständig stellt,
beantwortet der Platzhalter selbst, ohne den Dienst zu laden:
  GET /api/health     -> {"status": "ok"} (ladbar heißt erreichbar)
  GET /api/manifest   -> der zuletzt gesehene Steckbrief aus <daten>/server/manifeste.json, solange sich der Code
                         des Dienstes seitdem nicht geändert hat (Stand = Prüfsumme über den Inhalt seiner .py-Dateien;
                         nicht die Änderungszeit, die setzt jedes Ausrollen mit git archive neu)
Erst wenn es keinen gemerkten Steckbrief gibt oder etwas anderes gefragt wird, wird der Dienst importiert.
"""
import hashlib
import importlib
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

import anyio

from server_app.dienste import Dienst

log = logging.getLogger("bibelschule")

# Ein Import auf einmal: die Umgebungsvariablen gelten für den ganzen Prozess und werden nur während des
# Imports auf die Werte des Dienstes gesetzt (seine main.py liest sie genau dann).
_import_sperre = threading.Lock()


def importieren(dienst: Dienst, umgebung: dict[str, str]):
    """Importiert <paket>.main mit den Umgebungsvariablen des Dienstes und gibt dessen ASGI-App zurück."""
    with _import_sperre:
        pfad = str(dienst.pfad)
        if pfad not in sys.path:
            sys.path.append(pfad)
        vorher = {k: os.environ.get(k) for k in umgebung}
        os.environ.update(umgebung)
        try:
            start = time.perf_counter()
            modul = importlib.import_module(f"{dienst.paket}.main")
            log.info("Dienst %s geladen (%.0f ms)", dienst.name, (time.perf_counter() - start) * 1000)
            return modul.app
        finally:
            for k, v in vorher.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


class Manifeste:
    """Gemerkte Steckbriefe (eine kleine JSON-Datei), damit der Kern sie bekommt, ohne die Dienste zu laden."""

    def __init__(self, datei: Path):
        self.datei = datei
        self._sperre = threading.Lock()
        try:
            self._daten: dict[str, dict] = json.loads(datei.read_text("utf-8"))
        except (OSError, ValueError):
            self._daten = {}

    def abgeglichen(self, name: str) -> bool:
        """Hat dieser Dienst die Fächer schon einmal bekommen (siehe main.neue_dienste_abgleichen)?"""
        return name in self._daten.get("_abgeglichen", [])

    def merke_abgeglichen(self, name: str) -> None:
        with self._sperre:
            self._daten["_abgeglichen"] = sorted(set(self._daten.get("_abgeglichen", [])) | {name})
            self._speichern()

    def get(self, name: str, stand: str) -> dict | None:
        eintrag = self._daten.get(name)
        if isinstance(eintrag, dict) and eintrag.get("stand") == stand:
            return eintrag.get("manifest")
        return None

    def merken(self, name: str, stand: str, manifest: dict) -> None:
        with self._sperre:
            neu = {"stand": stand, "manifest": manifest}
            if self._daten.get(name) == neu:
                return
            self._daten[name] = neu
            self._speichern()

    def _speichern(self) -> None:
        """Aufruf nur unter self._sperre."""
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.datei.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._daten, ensure_ascii=False, indent=2), "utf-8")
        os.replace(tmp, self.datei)


async def _json_senden(send, status: int, daten: dict) -> None:
    body = json.dumps(daten, ensure_ascii=False).encode("utf-8")
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


class FaulerDienst:
    """ASGI-Platzhalter für einen Dienst: lädt ihn beim ersten echten Aufruf und reicht dann alles durch."""

    def __init__(self, dienst: Dienst, umgebung: dict[str, str], manifeste: Manifeste, lader=importieren):
        self.dienst = dienst
        self.umgebung = umgebung
        self.manifeste = manifeste
        self._lader = lader
        self._app = None
        self._stand: str | None = None

    @property
    def stand(self) -> str:
        """Code-Stand des Dienstes: ändert sich mit jedem Update, dann gilt ein gemerkter Steckbrief nicht mehr."""
        if self._stand is None:
            summe = hashlib.sha256()
            paket = self.dienst.pfad / self.dienst.paket
            for p in sorted(paket.rglob("*.py")):
                summe.update(str(p.relative_to(paket)).encode() + b"\0" + p.read_bytes() + b"\0")
            self._stand = summe.hexdigest()[:16]
        return self._stand

    @property
    def geladen(self) -> bool:
        return self._app is not None

    async def laden(self):
        if self._app is None:
            # Import im Thread: er liest Dateien und darf den Event-Loop (und damit alle anderen) nicht anhalten.
            app = await anyio.to_thread.run_sync(self._lader, self.dienst, self.umgebung)
            self._app = self._app or app
        return self._app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return
        pfad, methode = scope.get("path", ""), scope.get("method", "GET")
        if self._app is None and methode == "GET":
            if pfad == "/api/health":
                return await _json_senden(send, 200, {"status": "ok"})
            if pfad == "/api/manifest" and (gemerkt := self.manifeste.get(self.dienst.name, self.stand)) is not None:
                return await _json_senden(send, 200, gemerkt)
        app = await self.laden()
        if pfad == "/api/manifest" and methode == "GET":
            return await self._manifest_mitschreiben(app, scope, receive, send)
        await app(scope, receive, send)

    async def _manifest_mitschreiben(self, app, scope, receive, send):
        """Reicht den Steckbrief durch und merkt ihn sich für den nächsten Start."""
        status, teile = 0, []

        async def mitlesen(nachricht):
            nonlocal status
            if nachricht["type"] == "http.response.start":
                status = nachricht["status"]
            elif nachricht["type"] == "http.response.body":
                teile.append(nachricht.get("body", b""))
            await send(nachricht)

        await app(scope, receive, mitlesen)
        if status == 200:
            try:
                self.manifeste.merken(self.dienst.name, self.stand, json.loads(b"".join(teile)))
            except ValueError:
                pass


class Verteiler:
    """Interne ASGI-App: /<dienst>/api/… -> der Dienst sieht /api/… (wie früher in seinem eigenen Container)."""

    def __init__(self, dienste: dict[str, FaulerDienst]):
        self.dienste = dienste

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            while (await receive())["type"] != "lifespan.shutdown":
                await send({"type": "lifespan.startup.complete"})
            await send({"type": "lifespan.shutdown.complete"})
            return
        if scope["type"] != "http":
            return
        name, _, rest = scope["path"].lstrip("/").partition("/")
        dienst = self.dienste.get(name)
        if dienst is None:
            return await _json_senden(send, 404, {"detail": f"Unbekannter Dienst „{name}“."})
        prefix = "/" + name
        unter = dict(scope, path="/" + rest, root_path=scope.get("root_path", "") + prefix)
        if "raw_path" in scope and scope["raw_path"]:
            unter["raw_path"] = scope["raw_path"][len(prefix.encode()):] or b"/"
        await dienst(unter, receive, send)
