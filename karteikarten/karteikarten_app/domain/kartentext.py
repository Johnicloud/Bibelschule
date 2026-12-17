"""Zerlegt Karteikarten-Text in Blöcke (Text, Punkte, Nummern) – Gegenstück zu
`kern/frontend/src/domain/kartentext.js`, gleiche Regeln, damit Druckbogen und Anzeige übereinstimmen:
- Zeile beginnt mit „- “, „. “, „• “ oder „* “ → Aufzählungspunkt.
- Mindestens zwei aufeinanderfolgende Zeilen mit „1. “ / „2) “ → nummerierte Liste
  (eine einzelne Zeile wie „1. Mose 3,15“ bleibt Text).
- Alles andere bleibt Zeile für Zeile."""
import re
from dataclasses import dataclass, field

PUNKT = re.compile(r"^\s*[-.•*]\s+(.*)$")
NUMMER = re.compile(r"^\s*(\d{1,3})[.)]\s+(.*)$")


@dataclass
class Block:
    art: str                      # "text" | "punkte" | "nummern"
    zeilen: list[str] = field(default_factory=list)   # bei Listen: die Punkte ohne Zeichen
    start: int = 1


def zerlege_kartentext(text: str | None) -> list[Block]:
    zeilen = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    bloecke: list[Block] = []
    i = 0
    while i < len(zeilen):
        if PUNKT.match(zeilen[i]):
            punkte = []
            while i < len(zeilen) and (m := PUNKT.match(zeilen[i])):
                punkte.append(m.group(1)); i += 1
            bloecke.append(Block("punkte", punkte))
            continue
        n = NUMMER.match(zeilen[i])
        if n and i + 1 < len(zeilen) and NUMMER.match(zeilen[i + 1]):
            punkte = []
            while i < len(zeilen) and (m := NUMMER.match(zeilen[i])):
                punkte.append(m.group(2)); i += 1
            bloecke.append(Block("nummern", punkte, int(n.group(1))))
            continue
        if bloecke and bloecke[-1].art == "text":
            bloecke[-1].zeilen.append(zeilen[i])
        else:
            bloecke.append(Block("text", [zeilen[i]]))
        i += 1
    return bloecke
