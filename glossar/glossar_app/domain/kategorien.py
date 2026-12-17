"""Kategorien des Lexikons: Person, Ort, Begriff (fest) und eigene (z. B. Volk, Gegenstand).

Jeder Eintrag hat genau eine Kategorie (Schlüssel). Fehlt sie in alten Daten, gilt „begriff“.
`einordnen` ordnet vorhandene Einträge automatisch ein:
1. Herkunft: Einträge, die aus dem Personen- bzw. Ortsregister übernommen wurden (Register-Verweis), bekommen die
   Art dieses Registers. Zeigen die Verweise auf beide Arten, ist es unklar.
2. Sonst Name: Gibt es den Namen (gleich nach `namen.schluessel`) nur im Personen- oder nur im Ortsregister,
   gilt diese Art.
3. Alles andere bleibt „begriff“ und lässt sich mit einem Klick umstellen."""
import re
import unicodedata
from dataclasses import dataclass

from glossar_app.domain.namen import schluessel as namen_schluessel

BEGRIFF = "begriff"


@dataclass
class Kategorie:
    schluessel: str
    name: str            # Einzahl, z. B. „Person“
    mehrzahl: str        # für Reiter und Überschriften, z. B. „Personen“
    eigen: bool = False  # eigene Kategorie (löschbar)


FESTE = [
    Kategorie("person", "Person", "Personen"),
    Kategorie("ort", "Ort", "Orte"),
    Kategorie(BEGRIFF, "Begriff", "Begriffe"),
]

# Register-Art (Register-Dienst: personen | orte | allgemein) -> Kategorie
AUS_REGISTER_ART = {"personen": "person", "orte": "ort"}


def kategorie_aus_register_art(art: str | None) -> str | None:
    return AUS_REGISTER_ART.get((art or "").strip())


def neuer_schluessel(name: str, vorhandene: set[str]) -> str:
    """„Völker“ -> „voelker“; bei Gleichheit mit -2, -3 …"""
    t = (name or "").strip().casefold()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    t = unicodedata.normalize("NFKD", t)
    t = re.sub(r"[^a-z0-9]+", "-", "".join(c for c in t if not unicodedata.combining(c))).strip("-") or "kategorie"
    s, n = t, 2
    while s in vorhandene:
        s, n = f"{t}-{n}", n + 1
    return s


def einordnen(eintraege, register_arten: dict[str, str], register_namen: list[tuple[str, str]]) -> dict[str, tuple[str, str]]:
    """Je Eintrag-ID (kategorie, grund) mit grund „herkunft“, „name“ oder „unklar“.
    register_arten: register_id -> art; register_namen: [(name, art)] aller Register-Einträge."""
    namen: dict[str, set[str]] = {}
    for name, art in register_namen:
        k = kategorie_aus_register_art(art)
        if k:
            namen.setdefault(namen_schluessel(name), set()).add(k)
    ergebnis = {}
    for e in eintraege:
        herkunft = {kategorie_aus_register_art(register_arten.get(v.register_id)) for v in e.register_verweise} - {None}
        if len(herkunft) == 1:
            ergebnis[e.id] = (herkunft.pop(), "herkunft")
            continue
        treffer = namen.get(namen_schluessel(e.wort), set()) if not herkunft else set()
        if len(treffer) == 1:
            ergebnis[e.id] = (next(iter(treffer)), "name")
        else:
            ergebnis[e.id] = (BEGRIFF, "unklar")
    return ergebnis
