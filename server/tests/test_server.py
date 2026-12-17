"""Tests für den gemeinsamen Prozess: Auswahl der Dienste, Lazy-Laden, Verteiler, Oberfläche."""
import asyncio
import gzip
import json

import httpx
import pytest

from server_app.dienste import DIENSTE, Dienst, auswahl
from server_app.laden import FaulerDienst, Manifeste, Verteiler
from server_app.statisch import Oberflaeche


def anfrage(app, methode, pfad, **kw):
    async def los():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            return await c.request(methode, pfad, **kw)
    return asyncio.run(los())


async def mini_app(scope, receive, send):
    """Ein „Dienst“: antwortet mit seinem Pfad, /api/manifest mit einem Steckbrief."""
    if scope["path"] == "/api/manifest":
        body = json.dumps({"name": "x", "status": [{"key": "n", "label": "N"}]}).encode()
    else:
        body = json.dumps({"pfad": scope["path"], "root": scope.get("root_path", "")}).encode()
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": body})


def fauler(tmp_path, geladen: list, name="register"):
    dienst = Dienst(name, name)
    d = FaulerDienst(dienst, {}, Manifeste(tmp_path / "manifeste.json"),
                     lader=lambda dienst, env: geladen.append(dienst.name) or mini_app)
    d._stand = "1"
    return d


def test_auswahl_alle_mit_und_ohne():
    assert [d.name for d in auswahl("")] == [d.name for d in DIENSTE]
    assert [d.name for d in auswahl("register,karteikarten")] == ["karteikarten", "register"]
    assert "fragenki" not in [d.name for d in auswahl("-fragenki,-aufgabenleser")]
    with pytest.raises(ValueError, match="gibtsnicht"):
        auswahl("gibtsnicht")


def test_jeder_dienst_hat_sein_paket_im_repo():
    for d in DIENSTE:
        assert (d.pfad / d.paket / "main.py").is_file(), d.name


def test_umgebung_setzt_datenpfade_und_keine_selbstanmeldung(tmp_path):
    env = Dienst("register", "register", datei="register/register.json").umgebung(tmp_path, "http://127.0.0.1:9")
    assert env["DATA_FILE"] == str(tmp_path / "register" / "register.json")
    assert env["KERN_URL"] == "" and env["BIBEL_URL"] == "http://127.0.0.1:9/bibel"


def test_health_und_gemerkter_steckbrief_laden_den_dienst_nicht(tmp_path):
    geladen = []
    d = fauler(tmp_path, geladen)
    assert anfrage(d, "GET", "/api/health").json() == {"status": "ok"}
    assert geladen == []
    # Ohne gemerkten Steckbrief muss geladen werden – danach ist er gemerkt.
    assert anfrage(d, "GET", "/api/manifest").json()["name"] == "x" and geladen == ["register"]
    neu = fauler(tmp_path, geladen := [])
    assert anfrage(neu, "GET", "/api/manifest").json()["name"] == "x" and geladen == []
    # Neuer Code-Stand: der gemerkte Steckbrief gilt nicht mehr.
    neu2 = fauler(tmp_path, geladen := [])
    neu2._stand = "2"
    anfrage(neu2, "GET", "/api/manifest")
    assert geladen == ["register"]


def test_echte_anfrage_laedt_genau_einmal(tmp_path):
    geladen = []
    d = fauler(tmp_path, geladen)
    for _ in range(3):
        assert anfrage(d, "GET", "/api/entries").json()["pfad"] == "/api/entries"
    assert geladen == ["register"]


def test_verteiler_schneidet_den_dienstnamen_ab(tmp_path):
    v = Verteiler({"register": fauler(tmp_path, [])})
    r = anfrage(v, "GET", "/register/api/entries?x=1")
    assert r.json() == {"pfad": "/api/entries", "root": "/register"}
    assert anfrage(v, "GET", "/gibtsnicht/api/health").status_code == 404


def test_oberflaeche_gzip_cache_und_rueckfall(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>start</html>")
    (tmp_path / "assets" / "a-123.js").write_text("console.log(1)")
    (tmp_path / "assets" / "a-123.js.gz").write_bytes(gzip.compress(b"console.log(1)"))
    o = Oberflaeche(tmp_path)
    r = anfrage(o, "GET", "/assets/a-123.js", headers={"accept-encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip" and "immutable" in r.headers["cache-control"]
    assert r.text == "console.log(1)"   # httpx packt aus
    r = anfrage(o, "GET", "/fach/abc")
    assert r.text == "<html>start</html>" and r.headers["cache-control"] == "no-cache"
    assert anfrage(o, "GET", "/../../etc/passwd").text == "<html>start</html>"
    assert anfrage(o, "POST", "/").status_code == 405
