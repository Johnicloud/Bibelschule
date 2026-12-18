"""Liefert die gebaute Oberfläche (kern/frontend/dist) aus, wie vorher das nginx im Frontend-Container.

- vorkomprimiert: liegt <datei>.gz daneben und der Browser kann gzip, kommt diese (wie nginx gzip_static)
- /assets/… tragen einen Hash im Namen: ein Jahr im Browser behalten; alles andere „no-cache“
- unbekannte Pfade bekommen index.html (die Ansichten der Oberfläche leben im Browser)
"""
import mimetypes
from pathlib import Path

from starlette.responses import FileResponse, PlainTextResponse

mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("text/javascript", ".js")


class Oberflaeche:
    def __init__(self, ordner: Path):
        self.ordner = Path(ordner).resolve()

    def _datei(self, pfad: str) -> Path | None:
        ziel = (self.ordner / pfad.lstrip("/")).resolve()
        if ziel != self.ordner and self.ordner not in ziel.parents:
            return None   # ../ aus dem Ordner heraus
        return ziel if ziel.is_file() else None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return
        if scope["method"] not in ("GET", "HEAD"):
            return await PlainTextResponse("Methode nicht erlaubt", status_code=405)(scope, receive, send)
        pfad = scope["path"]
        datei = self._datei(pfad)
        if datei is None:
            datei = self._datei("index.html")
            if datei is None:
                return await PlainTextResponse("Oberfläche nicht gebaut (kern/frontend/dist fehlt).",
                                               status_code=404)(scope, receive, send)
        unveraenderlich = pfad.startswith("/assets/") and datei.name != "index.html"
        kopf = {"Cache-Control": "public, max-age=31536000, immutable" if unveraenderlich else "no-cache",
                "Vary": "Accept-Encoding"}
        art = mimetypes.guess_type(datei.name)[0] or "application/octet-stream"
        if art.startswith("text/") or art in ("application/javascript", "application/json", "image/svg+xml"):
            art_mit = art + "; charset=utf-8" if art.startswith("text/") or art == "application/javascript" else art
        else:
            art_mit = art
        annehmen = dict(scope.get("headers") or []).get(b"accept-encoding", b"")
        gz = datei.with_name(datei.name + ".gz")
        if b"gzip" in annehmen and gz.is_file():
            kopf["Content-Encoding"] = "gzip"
            antwort = FileResponse(gz, media_type=art_mit, headers=kopf)
        else:
            antwort = FileResponse(datei, media_type=art_mit, headers=kopf)
        await antwort(scope, receive, send)
