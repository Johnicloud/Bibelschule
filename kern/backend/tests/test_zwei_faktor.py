"""Zwei-Faktor-Anmeldung: TOTP-Rechnung (RFC-6238-Prüfwert) und Ablauf im AuthService."""
import pytest
from kern_app.application.auth_service import AuthService
from kern_app.domain import totp
from kern_app.domain.errors import InvalidInput, Unauthorized, ZweiterFaktorNoetig
import tempfile
from pathlib import Path

from kern_app.adapters.outbound.sqlite_session_store import SqliteSessionStore
from tests.test_auth_service import InMemoryAccounts

RFC_GEHEIMNIS = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"   # "12345678901234567890" aus RFC 6238


def test_rfc_6238_pruefwert():
    assert totp.code_zu(RFC_GEHEIMNIS, 59) == "287082"
    assert totp.code_zu(RFC_GEHEIMNIS, 1111111109) == "081804"


def test_pruefen_mit_toleranz_und_ohne_wiederholung():
    code = totp.code_zu(RFC_GEHEIMNIS, 1000)
    schritt = totp.pruefen(RFC_GEHEIMNIS, code, 1000 + 30)        # ein Schritt später noch gültig
    assert schritt == 1000 // 30
    assert totp.pruefen(RFC_GEHEIMNIS, code, 1000, letzter_schritt=schritt) is None   # schon benutzt
    assert totp.pruefen(RFC_GEHEIMNIS, code, 1000 + 120) is None   # zu alt
    assert totp.pruefen(RFC_GEHEIMNIS, "12ab", 1000) is None


def test_einrichtungs_adresse():
    adresse = totp.einrichtungs_adresse("ABC", "anna maria")
    assert adresse.startswith("otpauth://totp/Bibelschule:anna%20maria?secret=ABC&issuer=Bibelschule")


class Uhr:
    def __init__(self): self.t = 1_800_000_000.0
    def __call__(self): return self.t


@pytest.fixture
def uhr():
    return Uhr()


@pytest.fixture
def svc(uhr):
    s = AuthService(InMemoryAccounts(), SqliteSessionStore(Path(tempfile.mkdtemp()) / "s.db"), uhr=uhr)
    s.create_account("anna", "geheim123")
    return s


def einschalten(svc, uhr):
    konto = svc.accounts.get_by_username("anna")
    daten = svc.zwei_faktor_beginnen(konto.id)
    assert daten["adresse"].startswith("otpauth://totp/")
    codes = svc.zwei_faktor_bestaetigen(konto.id, totp.code_zu(daten["geheimnis"], uhr.t))
    uhr.t += 30   # nächster Code, der Bestätigungs-Code ist verbraucht
    return konto, daten["geheimnis"], codes


def test_ohne_2fa_reicht_das_passwort(svc):
    assert svc.login("anna", "geheim123")


def test_bestaetigen_mit_falschem_code_schaltet_nicht_ein(svc):
    konto = svc.accounts.get_by_username("anna")
    svc.zwei_faktor_beginnen(konto.id)
    with pytest.raises(InvalidInput):
        svc.zwei_faktor_bestaetigen(konto.id, "000000")
    assert svc.accounts.get_by_username("anna").totp_geheimnis is None


def test_bestaetigen_ohne_beginn(svc):
    with pytest.raises(InvalidInput):
        svc.zwei_faktor_bestaetigen(svc.accounts.get_by_username("anna").id, "123456")


def test_login_mit_2fa_fragt_nach_code(svc, uhr):
    _, geheimnis, codes = einschalten(svc, uhr)
    assert len(codes) == totp.ANZAHL_NOTFALLCODES
    with pytest.raises(ZweiterFaktorNoetig):
        svc.login("anna", "geheim123")
    with pytest.raises(ZweiterFaktorNoetig):
        svc.login("anna", "geheim123", "000000")
    with pytest.raises(Unauthorized):
        svc.login("anna", "falsch", totp.code_zu(geheimnis, uhr.t))
    assert svc.login("anna", "geheim123", totp.code_zu(geheimnis, uhr.t))


def test_derselbe_code_gilt_nur_einmal(svc, uhr):
    _, geheimnis, _ = einschalten(svc, uhr)
    code = totp.code_zu(geheimnis, uhr.t)
    svc.login("anna", "geheim123", code)
    with pytest.raises(ZweiterFaktorNoetig):
        svc.login("anna", "geheim123", code)


def test_notfallcode_gilt_einmal(svc, uhr):
    _, _, codes = einschalten(svc, uhr)
    assert svc.login("anna", "geheim123", codes[0])
    with pytest.raises(ZweiterFaktorNoetig):
        svc.login("anna", "geheim123", codes[0])
    assert len(svc.accounts.get_by_username("anna").notfallcodes) == totp.ANZAHL_NOTFALLCODES - 1


def test_abschalten_braucht_passwort_und_code(svc, uhr):
    konto, geheimnis, _ = einschalten(svc, uhr)
    with pytest.raises(Unauthorized):
        svc.zwei_faktor_abschalten(konto.id, "falsch", totp.code_zu(geheimnis, uhr.t))
    with pytest.raises(InvalidInput):
        svc.zwei_faktor_abschalten(konto.id, "geheim123", "000000")
    svc.zwei_faktor_abschalten(konto.id, "geheim123", totp.code_zu(geheimnis, uhr.t))
    assert svc.login("anna", "geheim123")


def test_admin_setzt_zurueck_und_meldet_ab(svc, uhr):
    konto, geheimnis, _ = einschalten(svc, uhr)
    token = svc.login("anna", "geheim123", totp.code_zu(geheimnis, uhr.t))
    svc.zwei_faktor_zuruecksetzen("anna")
    assert svc.current_account(token) is None
    assert svc.login("anna", "geheim123")
