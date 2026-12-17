"""Heikle Aktionen: Sie verlangen eine frische Anmeldung (höchstens 5 Minuten alt), sonst fragt Authentik neu nach
Passkey oder Passwort + Code. Eine Stelle für alle Regeln, die Middleware im Kern prüft sie für jede Anfrage
(auch für die an Dienste weitergereichten Wege /api/<dienst>/…).

Wunsch des Nutzers (Variante A, 2026-12-02): Löschen, Zusammenführen, Konten. Gemeint ist Löschen von ganzen
Sammlungen (Fach, Register, Kartendeck, Skript, Buch, Pensum, Predigt, Kommentar-Quelle, Dozent). Einzelne Karten,
Einträge, Verse oder Notizen zu löschen bleibt ohne Rückfrage, sonst müsste man beim Lernen ständig bestätigen.
Zusammenführen im Lexikon holt sich die Bestätigung vorher in der Oberfläche (POST /api/anmelden/frisch)."""
import re

_LOESCHEN = [
    r"/api/subjects/[^/]+",                    # Fach mit allem in allen Diensten
    r"/api/register/registers/[^/]+",
    r"/api/karteikarten/decks/[^/]+",
    r"/api/karteikarten/decks/[^/]+/sets",
    r"/api/skripte/skripte/[^/]+",
    r"/api/bibliothek/buecher/[^/]+",
    r"/api/lesenachweis/tasks/[^/]+",
    r"/api/predigten/predigten/[^/]+",
    r"/api/kommentare/quellen/[^/]+",
    r"/api/adressbuch/dozenten/[^/]+",
]
_REGELN = [(("DELETE",), re.compile(f"^{m}$")) for m in _LOESCHEN] + [
    (("POST", "PUT", "PATCH", "DELETE"), re.compile(r"^/api/accounts(/.*)?$")),   # Konten
    (("POST",), re.compile(r"^/api/anmelden/frisch$")),                         # vorab, z. B. Zusammenführen
]


def ist_heikel(methode: str, pfad: str) -> bool:
    return any(methode in methoden and muster.match(pfad) for methoden, muster in _REGELN)
