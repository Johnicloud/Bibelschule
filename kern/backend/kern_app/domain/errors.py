class NotFound(Exception):
    pass


class InvalidInput(Exception):
    pass


class Unauthorized(Exception):
    """Falsches Login oder keine/abgelaufene Sitzung."""


class ZweiterFaktorNoetig(Unauthorized):
    """Passwort stimmt, das Konto hat Zwei-Faktor-Anmeldung, aber es fehlt der Code (Oberfläche fragt danach)."""


class Forbidden(Exception):
    """Angemeldet, aber ohne die nötige Berechtigung (z. B. kein Admin)."""


class AnmeldungAbgelehnt(Exception):
    """OIDC: Token ungültig, abgelaufen, kein Zugang zur App oder kein zweiter Faktor."""


class BestaetigungNoetig(Exception):
    """Heikle Aktion: Die letzte echte Anmeldung ist zu alt, die Oberfläche holt eine erneute Bestätigung."""
