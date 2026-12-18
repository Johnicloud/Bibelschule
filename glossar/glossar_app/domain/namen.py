"""Namensvergleich für Duplikate im Lexikon: Umlaute, Groß/Klein und gängige Schreibvarianten biblischer Namen."""
import re
import unicodedata
from difflib import SequenceMatcher

# Reihenfolge zählt: erst Umlaut-Umschreibungen, dann Lautvarianten (Kaesarea = Cäsarea = Käsarea)
_VARIANTEN = [("ae", "a"), ("oe", "o"), ("ue", "u"), ("ph", "f"), ("th", "t"), ("ck", "k"), ("c", "k"),
              ("y", "i"), ("j", "i"), ("ss", "s")]


def schluessel(name: str, ohne_h: bool = False) -> str:
    """Vergleichsschlüssel: ohne Akzente, ß=ss, nur Buchstaben, Varianten vereinheitlicht."""
    t = unicodedata.normalize("NFKD", (name or "").strip()).casefold().replace("ß", "ss")
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z]", "", t)
    for alt, neu in _VARIANTEN:
        t = t.replace(alt, neu)
    if ohne_h:                         # Betlehem/Bethlehem schon gleich (th=t); stummes h nur „ähnlich“ (Abram/Abraham)
        t = t.replace("h", "")
    return re.sub(r"(.)\1+", r"\1", t)   # doppelte Buchstaben (Hanna/Hana)


def vergleiche(a: str, b: str) -> tuple[str, float] | None:
    """("gleich", 1.0), ("aehnlich", Ähnlichkeit) oder None."""
    ka, kb = schluessel(a), schluessel(b)
    if not ka or not kb:
        return None
    if ka == kb:
        return "gleich", 1.0
    if schluessel(a, True) == schluessel(b, True):
        return "aehnlich", 0.95
    kurz, lang = sorted((ka, kb), key=len)
    if len(kurz) >= 3 and lang.startswith(kurz) and len(lang) - len(kurz) <= 2:   # Elia/Elias, Mose/Moses
        return "aehnlich", 0.9
    ratio = SequenceMatcher(None, ka, kb).ratio()
    if len(kurz) >= 4 and ratio >= 0.85:
        return "aehnlich", round(ratio, 2)
    return None
