"""Ausgehender Adapter: das Dienstverzeichnis (Name -> URL, dauerhaft gemerkt) und HTTP zu den Diensten."""
import json
import logging
import threading
from pathlib import Path

import httpx

from kern_app.adapters.outbound.storage import atomic_write_text
from kern_app.application.ports import ServiceGateway

log = logging.getLogger(__name__)


def parse_services(text: str) -> dict[str, str]:
    """'karteikarten=http://karteikarten:8000,register=http://register:8000' -> {Name: URL}"""
    out = {}
    for part in (text or "").split(","):
        if "=" in part:
            name, url = part.split("=", 1)
            if name.strip() and url.strip():
                out[name.strip()] = url.strip().rstrip("/")
    return out


class HttpServiceGateway(ServiceGateway):
    """Das Verzeichnis kommt aus zwei Quellen: fest eingetragene Dienste (SERVICES) und Dienste, die sich
    selbst anmelden. Angemeldete bleiben in einer Datei erhalten, auch wenn der Kern neu startet.

    `timeout` gilt für die eigenen, schnellen Abfragen des Kerns (health/manifest/status) – die Startseite
    fragt das parallel für jedes Fach und jeden Dienst ab, da soll ein ausgefallener Dienst nicht lange bremsen.
    `forward_timeout` gilt nur für `forward()` (`/api/<dienst>/…`, von der Oberfläche durchgereicht): manche
    Dienste brauchen deutlich länger, etwa der aufgabenleser-/pdfcreator-Dienst beim Befragen von Ollama
    (bis zu 180 Sekunden, siehe dort) – ein kurzer Timeout hätte das fälschlich als „nicht erreichbar“ gemeldet."""

    def __init__(self, seed: dict[str, str] | None = None, registry_file: Path | None = None,
                 timeout: float = 3.0, forward_timeout: float = 200.0):
        self.timeout = timeout
        self.forward_timeout = forward_timeout
        self.registry_file = Path(registry_file) if registry_file else None
        self._lock = threading.Lock()
        # Ein gemeinsamer Client hält die Verbindungen zu den Diensten offen (Keep-alive), statt für jede der
        # vielen parallelen Status-Abfragen eine neue TCP-Verbindung aufzubauen. httpx.Client ist threadsicher.
        self._client = httpx.Client(limits=httpx.Limits(max_connections=64, max_keepalive_connections=32))
        self._entries: dict[str, dict] = {}
        if self.registry_file and self.registry_file.exists():
            self._entries = json.loads(self.registry_file.read_text("utf-8"))
        for name, url in (seed or {}).items():
            self._entries.setdefault(name, {"manifest": {}})["url"] = url

    def _save(self) -> None:
        if self.registry_file:
            atomic_write_text(self.registry_file, json.dumps(self._entries, ensure_ascii=False, indent=2))

    def names(self) -> list[str]:
        with self._lock:
            return list(self._entries)

    def register(self, name: str, url: str) -> None:
        with self._lock:
            self._entries.setdefault(name, {"manifest": {}})["url"] = url
            self._save()

    def _url(self, service: str) -> str:
        return self._entries[service]["url"]

    def _request(self, service: str, method: str, path: str, timeout: float | None = None, **kw) -> httpx.Response | None:
        try:
            return self._client.request(method, self._url(service) + path, timeout=timeout or self.timeout, **kw)
        except httpx.HTTPError as e:
            log.warning("Dienst %s nicht erreichbar: %s", service, e)
            return None

    def manifest(self, service: str, live: bool = True) -> dict:
        if live:
            r = self._request(service, "GET", "/api/manifest")
            if r is not None and r.status_code == 200:
                fresh = r.json()
                with self._lock:
                    if self._entries[service].get("manifest") != fresh:
                        self._entries[service]["manifest"] = fresh
                        self._save()
        return self._entries[service].get("manifest") or {}

    def list_subjects(self, service: str) -> list[dict] | None:
        r = self._request(service, "GET", "/api/subjects")
        return r.json() if r is not None and r.status_code == 200 else None

    def online(self, service: str) -> bool:
        r = self._request(service, "GET", "/api/health")
        return r is not None and r.status_code == 200

    def put_subject(self, service: str, subject_id: str, name: str) -> bool:
        r = self._request(service, "PUT", f"/api/subjects/{subject_id}", json={"name": name})
        return r is not None and r.status_code < 300

    def delete_subject(self, service: str, subject_id: str) -> bool:
        r = self._request(service, "DELETE", f"/api/subjects/{subject_id}")
        return r is not None and r.status_code < 300

    def status(self, service: str, subject_id: str) -> dict | None:
        r = self._request(service, "GET", f"/api/subjects/{subject_id}/status")
        return r.json() if r is not None and r.status_code == 200 else None

    def forward(self, service: str, method: str, path: str, query: str, body: bytes,
                content_type: str | None, range_header: str | None = None) -> tuple[int, bytes, str, dict[str, str]]:
        url = f"/api/{path}" + (f"?{query}" if query else "")
        headers = {}
        if content_type:
            headers["Content-Type"] = content_type
        if range_header:
            headers["Range"] = range_header      # Safari spielt Audio/Video nur ab, wenn der Server Teilstücke liefert
        r = self._request(service, method, url, content=body or None, headers=headers or None, timeout=self.forward_timeout)
        if r is None:
            detail = json.dumps({"detail": f"Der Dienst „{service}“ ist gerade nicht erreichbar."}, ensure_ascii=False)
            return 502, detail.encode("utf-8"), "application/json", {}
        extra = {k: r.headers[k] for k in ("accept-ranges", "content-range") if k in r.headers}
        return r.status_code, r.content, r.headers.get("content-type", "application/json"), extra
