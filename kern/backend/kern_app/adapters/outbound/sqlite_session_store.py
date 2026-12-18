"""Ausgehender Adapter: Sitzungen dauerhaft in SQLite (data/sitzungen.db), übersteht Neustarts.

Regel „selten, aber sicher“ (wie app-kern ≥ 1.2.0, Proxmox-Repo docs/40-dienste/212-authentik.md):
- gleitend LEERLAUF (30 Tage): jede Benutzung schiebt die Frist weiter,
- höchstens HOECHST (90 Tage) ab Anmeldung, dann neu anmelden.
Gespeichert wird nur der SHA-256-Hash des Cookies, nie das Cookie selbst. Wer die Datei liest, kann sich damit
nicht anmelden (das Refresh-Token gilt nur zusammen mit dem Client-Secret, das nicht in data/ liegt). Dazu: `sid` der Authentik-Sitzung (für den Rückkanal) und `bestaetigt` (Zeit der letzten echten
Anmeldung, für heikle Aktionen)."""
import hashlib
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path

from kern_app.application.ports import Sitzung, SessionStore

TAG = 24 * 60 * 60
# Benutzung nur alle 5 Minuten schreiben: spart Schreibzugriffe, die 30-Tage-Frist ändert das nicht spürbar.
SCHREIB_ABSTAND = 300


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class SqliteSessionStore(SessionStore):
    def __init__(self, path: Path, leerlauf_tage: float = 30, hoechst_tage: float = 90,
                 uhr: Callable[[], float] = time.time):
        self.path = Path(path)
        self.leerlauf = leerlauf_tage * TAG
        self.hoechst = hoechst_tage * TAG
        self.uhr = uhr
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("""CREATE TABLE IF NOT EXISTS sitzungen (
            token_hash TEXT PRIMARY KEY, konto TEXT NOT NULL, erstellt REAL NOT NULL, zuletzt REAL NOT NULL,
            sid TEXT, bestaetigt REAL)""")
        spalten = {r[1] for r in self._db.execute("PRAGMA table_info(sitzungen)")}
        if "refresh_token" not in spalten:
            self._db.execute("ALTER TABLE sitzungen ADD COLUMN refresh_token TEXT NOT NULL DEFAULT ''")
            self._db.execute("ALTER TABLE sitzungen ADD COLUMN lebenszeichen REAL NOT NULL DEFAULT 0")
        self._db.execute("CREATE INDEX IF NOT EXISTS sitzungen_konto ON sitzungen(konto)")
        self._db.execute("CREATE INDEX IF NOT EXISTS sitzungen_sid ON sitzungen(sid)")
        self.aufraeumen()

    def aufraeumen(self) -> int:
        jetzt = self.uhr()
        with self._lock:
            return self._db.execute("DELETE FROM sitzungen WHERE zuletzt < ? OR erstellt < ?",
                                    (jetzt - self.leerlauf, jetzt - self.hoechst)).rowcount

    def create(self, account_id: str, sid: str | None = None, bestaetigt: float | None = None) -> str:
        token = secrets.token_urlsafe(32)
        jetzt = self.uhr()
        with self._lock:
            self._db.execute("INSERT INTO sitzungen (token_hash, konto, erstellt, zuletzt, sid, bestaetigt) "
                             "VALUES (?,?,?,?,?,?)",
                             (_hash(token), account_id, jetzt, jetzt, sid, bestaetigt if bestaetigt else jetzt))
        return token

    def get(self, token: str) -> Sitzung | None:
        if not token:
            return None
        h = _hash(token)
        jetzt = self.uhr()
        with self._lock:
            row = self._db.execute("SELECT konto, erstellt, zuletzt, sid, bestaetigt, refresh_token, lebenszeichen "
                                   "FROM sitzungen WHERE token_hash=?",
                                   (h,)).fetchone()
            if row is None:
                return None
            konto, erstellt, zuletzt, sid, bestaetigt, refresh_token, lebenszeichen = row
            if jetzt - zuletzt > self.leerlauf or jetzt - erstellt > self.hoechst:
                self._db.execute("DELETE FROM sitzungen WHERE token_hash=?", (h,))
                return None
            if jetzt - zuletzt > SCHREIB_ABSTAND:
                self._db.execute("UPDATE sitzungen SET zuletzt=? WHERE token_hash=?", (jetzt, h))
        return Sitzung(account_id=konto, erstellt=erstellt, sid=sid, bestaetigt=bestaetigt,
                       refresh_token=refresh_token, lebenszeichen=lebenszeichen)

    def account_id_for(self, token: str) -> str | None:
        s = self.get(token)
        return s.account_id if s else None

    def set_bestaetigt(self, token: str, zeit: float) -> None:
        with self._lock:
            self._db.execute("UPDATE sitzungen SET bestaetigt=? WHERE token_hash=?", (zeit, _hash(token)))

    def set_oidc(self, token: str, *, sid: str | None = None, refresh_token: str | None = None,
                 lebenszeichen: float | None = None, bestaetigt: float | None = None) -> None:
        felder = {k: v for k, v in (("sid", sid), ("refresh_token", refresh_token), ("lebenszeichen", lebenszeichen),
                                    ("bestaetigt", bestaetigt)) if v is not None}
        if not felder:
            return
        with self._lock:
            self._db.execute(f"UPDATE sitzungen SET {', '.join(k + '=?' for k in felder)} WHERE token_hash=?",
                             (*felder.values(), _hash(token)))

    def delete(self, token: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM sitzungen WHERE token_hash=?", (_hash(token),))

    def delete_for_account(self, account_id: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM sitzungen WHERE konto=?", (account_id,))

    def delete_for_sid(self, sid: str) -> int:
        if not sid:
            return 0
        with self._lock:
            return self._db.execute("DELETE FROM sitzungen WHERE sid=?", (sid,)).rowcount
