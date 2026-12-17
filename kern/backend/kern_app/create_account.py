"""Legt ein Admin-Konto an. Läuft innerhalb des Containers, Aufruf über ../neues-konto.sh im Projektordner.
Wer Shell-Zugriff auf den Container hat, hat ohnehin schon vollen Zugriff auf die Daten – darum immer Admin;
weitere, nicht-Admin-Konten legt ein Admin bequemer über die Oberfläche an."""
import os
import sys
from pathlib import Path

from kern_app.adapters.outbound.json_account_repository import JsonAccountRepository
from kern_app.adapters.outbound.sqlite_session_store import SqliteSessionStore
from kern_app.application.auth_service import AuthService
from kern_app.domain.errors import InvalidInput


def main() -> None:
    if len(sys.argv) != 3:
        print("Nutzung: python -m kern_app.create_account <benutzername> <passwort>")
        raise SystemExit(1)
    username, password = sys.argv[1], sys.argv[2]

    data_dir = Path(os.getenv("DATA_FILE") or Path(__file__).resolve().parents[1] / "data" / "subjects.json").parent
    auth = AuthService(JsonAccountRepository(data_dir / "accounts.json"), SqliteSessionStore(data_dir / "sitzungen.db"))
    try:
        account = auth.create_account(username, password, is_admin=True)
    except InvalidInput as e:
        print(f"Fehler: {e}")
        raise SystemExit(1)
    print(f"Admin-Konto „{account.username}“ angelegt.")


if __name__ == "__main__":
    main()
