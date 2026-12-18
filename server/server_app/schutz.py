"""Was vorher das nginx vor der App erledigte: Größengrenze für Anfragen und gzip nur für Text.

- Groessengrenze: wie `client_max_body_size 200m`. Öffentliche Wege (Anmeldung) bekommen nur wenige KB, sonst
  könnte jemand ohne Anmeldung mit einer riesigen Anfrage den Speicher füllen.
- TextKomprimieren: gzip nur für JSON/Text/JS/SVG und nur bis 8 MB; Dateien (PDF, Bilder, Audio, Video) und
  Teilstücke (Range) gehen unverändert durch, sonst würde ein 150-MB-Skript im Speicher ein zweites Mal gepackt.
"""
import gzip
import json

KOMPRIMIERBAR = ("application/json", "text/", "application/javascript", "image/svg+xml", "application/xml")


class _ZuGross(Exception):
    pass


async def _abweisen(send, grenze: int) -> None:
    body = json.dumps({"detail": f"Die Anfrage ist zu groß (höchstens {grenze // (1024 * 1024) or 1} MB)."},
                      ensure_ascii=False).encode()
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                            (b"connection", b"close")]})
    await send({"type": "http.response.body", "body": body})


class Groessengrenze:
    def __init__(self, app, grenze: int = 210 * 1024 * 1024, klein: int = 64 * 1024,
                 kleine_pfade: frozenset[str] = frozenset()):
        self.app, self.grenze, self.klein, self.kleine_pfade = app, grenze, klein, kleine_pfade

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        grenze = self.klein if scope.get("path", "") in self.kleine_pfade else self.grenze
        laenge = dict(scope.get("headers") or []).get(b"content-length")
        if laenge is not None and laenge.isdigit() and int(laenge) > grenze:
            return await _abweisen(send, grenze)
        gelesen, gestartet = 0, False

        async def zaehlen():
            nonlocal gelesen
            nachricht = await receive()
            if nachricht["type"] == "http.request":
                gelesen += len(nachricht.get("body", b""))
                if gelesen > grenze:
                    raise _ZuGross()
            return nachricht

        async def merken(nachricht):
            nonlocal gestartet
            if nachricht["type"] == "http.response.start":
                gestartet = True
            await send(nachricht)

        try:
            await self.app(scope, zaehlen, merken)
        except _ZuGross:
            if not gestartet:
                await _abweisen(send, grenze)


class TextKomprimieren:
    def __init__(self, app, minimum: int = 512, hoechstens: int = 8 * 1024 * 1024, stufe: int = 5):
        self.app, self.minimum, self.hoechstens, self.stufe = app, minimum, hoechstens, stufe

    async def __call__(self, scope, receive, send):
        kopf = dict(scope.get("headers") or []) if scope["type"] == "http" else {}
        if scope["type"] != "http" or b"gzip" not in kopf.get(b"accept-encoding", b"") or b"range" in kopf:
            return await self.app(scope, receive, send)
        start, teile, groesse, durch = None, [], 0, False

        async def senden(nachricht):
            nonlocal start, groesse, durch
            if durch:
                return await send(nachricht)
            if nachricht["type"] == "http.response.start":
                antwortkopf = {k.lower(): v for k, v in nachricht.get("headers", [])}
                art = antwortkopf.get(b"content-type", b"").decode("latin-1")
                if b"content-encoding" in antwortkopf or not art.startswith(KOMPRIMIERBAR):
                    durch = True
                    return await send(nachricht)
                start = nachricht
                return
            if nachricht["type"] != "http.response.body":
                return await send(nachricht)
            teile.append(nachricht.get("body", b""))
            groesse += len(teile[-1])
            if groesse > self.hoechstens:       # zu groß zum Packen im Speicher: unverändert weiter
                durch = True
                await send(start)
                return await send({"type": "http.response.body", "body": b"".join(teile),
                                   "more_body": nachricht.get("more_body", False)})
            if nachricht.get("more_body"):
                return
            body = b"".join(teile)
            if len(body) < self.minimum:
                await send(start)
                return await send({"type": "http.response.body", "body": body})
            gepackt = gzip.compress(body, self.stufe)
            kopfzeilen = [(k, v) for k, v in start.get("headers", []) if k.lower() not in (b"content-length", b"vary")]
            kopfzeilen += [(b"content-encoding", b"gzip"), (b"vary", b"Accept-Encoding"),
                           (b"content-length", str(len(gepackt)).encode())]
            await send({**start, "headers": kopfzeilen})
            await send({"type": "http.response.body", "body": gepackt})

        await self.app(scope, receive, senden)
