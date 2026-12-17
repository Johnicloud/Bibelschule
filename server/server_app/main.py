"""Die ganze Bibelschule in EINEM Python-Prozess (statt 18 Containern).

Zwei Ports im selben Prozess:
  PORT (8170, nach außen)      Kern unter /api/… und die Oberfläche (vorher nginx im Frontend-Container)
  INTERN_PORT (8171, nur 127.0.0.1)   alle Dienste unter /<dienst>/api/…, so wie der Kern sie früher unter
                                      http://<dienst>:8000 erreichte. Nur von diesem Rechner aus erreichbar,
                                      die Dienste haben keine eigene Anmeldung (die macht der Kern).

Der Kern spricht weiter über HTTP mit den Diensten (sein Port ServiceGateway bleibt unverändert), nur eben
über 127.0.0.1. Ein Dienst wird erst geladen, wenn er wirklich gebraucht wird (laden.py).

Start:  python -m server_app.main          (aus dem Ordner server/, siehe deploy/lxc/)
"""
import asyncio
import logging
import os
import sys
from pathlib import Path

import uvicorn

from server_app.dienste import KERN, WURZEL, auswahl
from server_app.laden import FaulerDienst, Manifeste, Verteiler, importieren
from server_app.schutz import Groessengrenze, TextKomprimieren
from server_app.statisch import Oberflaeche

log = logging.getLogger("bibelschule")


def einstellungen() -> dict:
    return {
        "daten": Path(os.getenv("DATEN") or WURZEL / "data").resolve(),
        "oberflaeche": Path(os.getenv("OBERFLAECHE") or WURZEL / "kern" / "frontend" / "dist"),
        "host": os.getenv("HOST", "0.0.0.0"),
        "port": int(os.getenv("PORT", "8170")),
        "intern_port": int(os.getenv("INTERN_PORT", "8171")),
        "dienste": auswahl(os.getenv("DIENSTE")),
    }


class Weiche:
    """Öffentliche App: /api/… an den Kern, alles andere an die Oberfläche."""

    def __init__(self, kern, oberflaeche):
        self.kern = TextKomprimieren(kern)
        self.oberflaeche = oberflaeche

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            while (await receive())["type"] != "lifespan.shutdown":
                await send({"type": "lifespan.startup.complete"})
            await send({"type": "lifespan.shutdown.complete"})
            return
        pfad = scope.get("path", "")
        if pfad == "/api" or pfad.startswith("/api/"):
            return await self.kern(scope, receive, send)
        await self.oberflaeche(scope, receive, send)


def bauen(e: dict):
    """Baut beide ASGI-Apps. Gibt (öffentlich, intern, dienste) zurück."""
    intern_url = f"http://127.0.0.1:{e['intern_port']}"
    manifeste = Manifeste(e["daten"] / "server" / "manifeste.json")
    dienste = {d.name: FaulerDienst(d, d.umgebung(e["daten"], intern_url), manifeste) for d in e["dienste"]}

    # Der Kern kennt alle Dienste fest (keine Selbstanmeldung) und gleicht beim Start nicht ab: jeder Dienst hat
    # seine Fächer schon in seinen Daten, ein Abgleich würde nur alle Dienste sofort laden. „Dienste abgleichen“
    # auf der Konto-Seite (POST /api/sync) geht weiterhin.
    kern_env = KERN.umgebung(e["daten"], intern_url)
    kern_env["SERVICES"] = ",".join(f"{name}={intern_url}/{name}" for name in dienste)
    kern_env.setdefault("KERN_START_ABGLEICH", os.getenv("KERN_START_ABGLEICH", "aus"))
    kern = importieren(KERN, kern_env)
    oeffentliche = frozenset(sys.modules["kern_app.adapters.inbound.api"].PUBLIC_PATHS)
    oeffentlich = Groessengrenze(Weiche(kern, Oberflaeche(e["oberflaeche"])), kleine_pfade=oeffentliche)
    return oeffentlich, Verteiler(dienste), dienste


def neue_dienste_abgleichen(dienste: dict[str, FaulerDienst]) -> None:
    """Ein Dienst, der hier noch nie abgeglichen wurde (z. B. frisch aus neuer-dienst.sh), bekommt einmal alle
    Fächer – früher geschah das bei seiner Selbstanmeldung beim Kern. Bekannte Dienste bleiben ungeladen."""
    subjects = sys.modules["kern_app.main"].subjects
    for name, dienst in dienste.items():
        if dienst.manifeste.abgeglichen(name):
            continue
        faecher = subjects.list_subjects()
        if all(subjects.gateway.put_subject(name, f.id, f.name) for f in faecher):
            dienst.manifeste.merke_abgeglichen(name)
            log.info("Dienst %s abgeglichen (%d Fächer)", name, len(faecher))
        else:
            log.warning("Dienst %s: Abgleich unvollständig, beim nächsten Start wieder", name)


class _OhneSignale(uvicorn.Server):
    """Der interne Server überlässt Strg+C/SIGTERM dem öffentlichen (sonst fangen beide dieselben Signale)."""

    def capture_signals(self):
        import contextlib
        return contextlib.nullcontext()


async def laufen(e: dict) -> None:
    import anyio.to_thread
    # Eine Anfrage belegt bis zu drei Threads (Kern -> Dienst -> Bibel-Dienst). Mit mehr Plätzen als dem
    # Standard (40) kann eine volle Startseite nie auf sich selbst warten.
    anyio.to_thread.current_default_thread_limiter().total_tokens = int(os.getenv("THREADS", "100"))

    oeffentlich, intern, dienste = bauen(e)
    log.info("Bibelschule: Port %s (Oberfläche + Kern), intern 127.0.0.1:%s, %d Dienste, Daten %s",
             e["port"], e["intern_port"], len(e["dienste"]), e["daten"])
    innen = _OhneSignale(uvicorn.Config(intern, host="127.0.0.1", port=e["intern_port"], log_level="warning",
                                        access_log=False, lifespan="off", timeout_keep_alive=30))
    aussen = uvicorn.Server(uvicorn.Config(oeffentlich, host=e["host"], port=e["port"], lifespan="off",
                                           proxy_headers=True,
                                           forwarded_allow_ips=os.getenv("FORWARDED_ALLOW_IPS", "127.0.0.1"),
                                           access_log=os.getenv("ZUGRIFFSLOG", "aus") == "an"))
    innen_aufgabe = asyncio.create_task(innen.serve())

    async def abgleich_nach_start():
        while not innen.started:
            await asyncio.sleep(0.2)
        await asyncio.to_thread(neue_dienste_abgleichen, dienste)
    abgleich = asyncio.create_task(abgleich_nach_start())
    try:
        await aussen.serve()
    finally:
        abgleich.cancel()
        innen.should_exit = True
        await innen_aufgabe


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stdout)
    asyncio.run(laufen(einstellungen()))


if __name__ == "__main__":
    main()
