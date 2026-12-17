from kern_app.adapters.outbound.sqlite_session_store import TAG, SqliteSessionStore


class Uhr:
    def __init__(self): self.t = 1_800_000_000.0
    def __call__(self): return self.t


def test_sitzung_uebersteht_neustart(tmp_path):
    uhr = Uhr()
    token = SqliteSessionStore(tmp_path / "s.db", uhr=uhr).create("konto-1")
    neu = SqliteSessionStore(tmp_path / "s.db", uhr=uhr)          # „Neustart“
    assert neu.account_id_for(token) == "konto-1"


def test_nur_hash_wird_gespeichert(tmp_path):
    token = SqliteSessionStore(tmp_path / "s.db").create("konto-1")
    assert token.encode() not in (tmp_path / "s.db").read_bytes()


def test_30_tage_gleitend(tmp_path):
    uhr = Uhr()
    store = SqliteSessionStore(tmp_path / "s.db", uhr=uhr)
    token = store.create("konto-1")
    for _ in range(3):                      # 3 x 25 Tage mit Benutzung: bleibt
        uhr.t += 25 * TAG
        assert store.account_id_for(token) == "konto-1"
    uhr.t += 31 * TAG                       # 31 Tage ohne Benutzung: weg
    assert store.account_id_for(token) is None


def test_hoechstens_90_tage(tmp_path):
    uhr = Uhr()
    store = SqliteSessionStore(tmp_path / "s.db", uhr=uhr)
    token = store.create("konto-1")
    for _ in range(4):
        uhr.t += 20 * TAG
        assert store.account_id_for(token) == "konto-1"
    uhr.t += 11 * TAG                       # 91 Tage seit Anmeldung, trotz Benutzung
    assert store.account_id_for(token) is None


def test_loeschen_konto_und_sid(tmp_path):
    store = SqliteSessionStore(tmp_path / "s.db")
    a = store.create("konto-1", sid="sid-a")
    b = store.create("konto-1", sid="sid-b")
    c = store.create("konto-2")
    assert store.delete_for_sid("sid-a") == 1
    assert store.account_id_for(a) is None and store.account_id_for(b) == "konto-1"
    store.delete_for_account("konto-1")
    assert store.account_id_for(b) is None and store.account_id_for(c) == "konto-2"
    store.delete(c)
    assert store.account_id_for(c) is None and store.account_id_for("gibt-es-nicht") is None


def test_bestaetigt(tmp_path):
    uhr = Uhr()
    store = SqliteSessionStore(tmp_path / "s.db", uhr=uhr)
    token = store.create("konto-1", bestaetigt=uhr.t - 100)
    assert store.get(token).bestaetigt == uhr.t - 100
    store.set_bestaetigt(token, uhr.t)
    assert store.get(token).bestaetigt == uhr.t
