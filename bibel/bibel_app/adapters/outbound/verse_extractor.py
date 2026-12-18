"""Ausgehender Adapter: liest den eigentlichen Bibeltext (Verse) aus der PDF heraus, je Buch innerhalb seines
Seitenbereichs (von `buchseiten_erkennen` in pdf_text.py, also schon bekannt, wo ein Buch beginnt und endet).

Kein OCR, keine KI – aber anders als eine reine Textbereinigung über rohen Fließtext: PyMuPDF liefert je
Textabschnitt (Span) Schriftart UND -größe, und die Schlachter-PDF nutzt das sehr konsequent:
- Fließtext steht in `*-Regular`, die Verszahl direkt davor in einer FETTEN Schriftart und etwas kleiner
  (z. B. `Utopia-Semibold`, ~88 % der Fließtextgröße) – eine Verszahl lässt sich daran sicher erkennen, nicht
  nur über "Zahl am Zeilenanfang" (das verwechselte z. B. eine Jahreszahl leicht mit einer neuen Versgrenze).
- Fußnotenzeichen mitten im Satz UND die Fußnoten selbst am Seitenende sind deutlich KLEINER als der Fließtext
  (< 80 % dessen Größe) – fallen jetzt komplett weg, statt wie zuvor nur über eine Regelerkennung für ganze
  Fußnotenzeilen (einzelne Fußnotenzeichen mitten im Wort, z. B. "Welt" + hochgestelltes "b", blieben bisher
  als "Weltb" im Text stehen). ABER: der Gottesname "HERR" steht in dieser Ausgabe in Kapitälchen (auch in
  kursiven Psalm-Überschriften) – nur das "H" in normaler Größe, "ERR"/"ERRN" in derselben kleinen Schriftgröße
  wie ein Fußnotenzeichen (~69 % statt < 80 % wie erwartet, keine klare Trennung über die Größe allein möglich)!
  Unterschieden wird darum über die LÄNGE (ein Fußnotenzeichen ist immer genau ein Zeichen, ein Kapitälchen-
  Rest mehrere) UND darüber, ob die ZEILE daneben noch normal großen Fließtext hat: ein mehrzeichiger kleiner
  Abschnitt in einer sonst normal großen Zeile ist ein Kapitälchen-Rest (bleibt stehen, z. B. "H" + "ERR" wird
  wieder "HERR"), eine ZEILE, die komplett nur aus kleinen Abschnitten besteht, ist eine echte Fußnotenzeile
  (fällt weiterhin weg) – ein einzelnes Fußnotenzeichen fällt so oder so immer weg.
- Zwischenüberschriften ("Die Hochzeit von Kana", manchmal zweizeilig mit einer Art Augenbraue darüber, z. B.
  "Jesus und Nikodemus." + "Die Notwendigkeit der Wiedergeburt") stehen kursiv, meist direkt gefolgt von einer
  Bibelstellen-Zeile (wie die Querverweis-Erkennung unten) – beides fiel bisher nicht zuverlässig weg und
  landete mitten im Verstext.
- Der Buchtitel am Anfang jedes Buches ("Das Evangelium nach Johannes") steht deutlich GRÖSSER als der Fließtext
  (über 120 % dessen Größe) – fällt ebenfalls weg, sonst hinge er am ersten Vers.

Eine per OCR erkannte Textebene (siehe fraktur_ocr.py, für ein gescanntes Faksimile ohne eigenen Text) kennt
keine fetten Verszahlen – jedes Zeichen kommt dort gleich gewichtet heraus. Findet eine Zeile keine Verszahl
über die Schriftart, fällt `_regelbasierte_marken` auf die alte, reine Textregel zurück (Zahl am Zeilenanfang
oder nach Satzzeichen + 1-2 Leerzeichen, gefolgt von einem Großbuchstaben) – dieselbe (ungefähre) Güte wie vor
dieser Umstellung, nur dort, wo das Schriftbild selbst keine bessere Information hergibt.

Bekannte Lücke bleibt dieselbe wie vorher, nur kleiner: Vers 1 eines Kapitels steht im Druck nie mit einer
eigenen Zahl da. Jede verworfene Zwischenüberschrift (siehe oben) ist ein KANDIDAT für eine genaue Kapitel-
grenze – aber erst, wenn danach tatsächlich eine Verszahl kommt, die kleiner ist als die zuletzt gesehene
(derselbe Hinweis, der schon vorher ein neues Kapitel erkannte): eine Seite hat oft MEHRERE Zwischenüber-
schriften (z. B. "Die erste Tempelreinigung" mitten in Johannes 2, lange vor dessen Ende), nur die, der
unmittelbar eine solche Verszahl-Rücksetzung folgt, ist wirklich ein Kapitelanfang (siehe `_verse_aus_marken`:
der Kandidat direkt vor dieser Rücksetzung gewinnt). Ohne eine Überschrift unmittelbar vor der Rücksetzung
bleibt die bekannte Lücke wie zuvor: der unnummerierte Vers 1 hängt am Ende des letzten Verses des vorigen
Kapitels. Ergebnisse sind weiterhin ein Vorschlag zum Prüfen und Nachbessern (siehe Projektnotizen,
Entscheidungen), keine redaktionell geprüfte Ausgabe."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field


from bibel_app.application.ports import VerseExtractor
from bibel_app.domain.bible import find_book

_LIGATUREN = {"ﬂ": "fl", "ﬁ": "fi", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}
_QUERVERWEIS_TEIL = re.compile(r"^([1-5]?\s*\.?\s*[^\W\d_][^\d,:;\-–—]*?)\s*\d")
_QUERVERWEIS_FORTSETZUNG = re.compile(r"^\d")   # z. B. "6,44-45" nach "Joh 17,6;" – dasselbe Buch, nicht wiederholt
_KOPF_Y = 42.0                 # Seitenzahl + Buch/Kapitel-Kopfzeile stehen nie weiter unten als das
_FUSSNOTE_ANTEIL = 0.80         # Spannen unter 80 % der Fließtextgröße sind Fußnoten(-zeichen), kein Verstext
_VERSZAHL_MIN_ANTEIL = 0.80
_VERSZAHL_MAX_ANTEIL = 0.97
_KOERPER_MIN_ANTEIL = 0.97       # ab hier gilt eine Spanne als normal großer Fließtext
_TITEL_ANTEIL = 1.2             # Spannen über 120 % der Fließtextgröße sind ein Buchtitel, kein Verstext
_BUCHTITEL_ANTEIL = 1.4         # ab 140 % und fett: der Titel am Anfang eines Buches (Buchgrenze)
_UNPLAUSIBLER_SPRUNG = 15       # z. B. "782 Jahre" in einem Stammbaum-Kapitel – keine echte Versgrenze


def _ist_fett(font: str) -> bool:
    f = font.lower()
    return "bold" in f or "semibold" in f or "black" in f


def _ist_kursiv(font: str) -> bool:
    f = font.lower()
    return "italic" in f or "oblique" in f


def _ist_querverweis_zeile(zeile: str) -> bool:
    """Eine Zeile aus nichts als Bibelstellen (Buch + Zahl), durch Semikolon getrennt, z. B.
    "Ps 104,2; Jos 45,7; 2Kor 4,6" – keine echte Verszeile, auch wenn sie Ziffern enthält. Bei mehreren
    Stellen aus demselben Buch bleibt der Buchname oft nur beim ersten Mal stehen (z. B. "Joh 17,6; 6,44-45" –
    das zweite Stück gilt weiter für Johannes), ein solches Stück zählt mit, wenn vorher schon ein Buch erkannt wurde."""
    if not zeile or len(zeile) > 120:
        return False
    teile = [t.strip() for t in zeile.split(";") if t.strip()]
    if not teile:
        return False
    hat_buch = False
    for teil in teile:
        treffer = _QUERVERWEIS_TEIL.match(teil)
        if treffer and find_book(treffer.group(1)) is not None:
            hat_buch = True
            continue
        if hat_buch and _QUERVERWEIS_FORTSETZUNG.match(teil):
            continue
        return False
    return hat_buch


@dataclass
class _Zeile:
    text: str
    vers_marken: list[tuple[int, int]]   # (Stelle INNERHALB von text, Zahl)
    nur_kursiv: bool
    kapitel_anfang: bool = False         # links daneben steht die große Kapitelzahl (Grafik), siehe `_kapitelzahlen`
    psalm_nummer: int | None = None      # Zeile ist die Psalm-Überschrift „Psalm 23“
    abgesetzt: bool = False              # deutlich mehr Abstand nach oben als zwischen zwei Fließtextzeilen
    buchtitel: bool = False              # „Das Evangelium nach Johannes“ (sehr groß, fett): Grenze zwischen Büchern
    kapitaelchen: str | None = None      # ganze Zeile in Kapitälchen (Teil-Überschrift), so wie gedruckt
    doppel_marken: list = field(default_factory=list)   # [(Stelle, Kapitel, Vers)] aus „[14,1]“ (andere Zählung)

    @property
    def leer(self) -> bool:
        return not self.text.strip()


@dataclass
class Buchtext:
    """Ergebnis für ein Buch: die Verse samt Abschnitts-Überschrift und Parallelstellen (falls der Druck vor
    diesem Vers eine hat) und Hinweise für die Prüfliste (Kapitelgrenzen, die nur unsicher erkannt wurden)."""
    verse: list[tuple[int, int, str]]
    abschnitte: dict[tuple[int, int], tuple[str | None, list[str]]]
    hinweise: list[str]


_VERS_ZEILENANFANG = re.compile(r"^(\d{1,3})\s+(?=[A-ZÄÖÜ„\"\[])")
_VERS_MITTEN = re.compile(r"([.!?:;])\s{1,2}(\d{1,3})\s+(?=[A-ZÄÖÜ„\"\[])")


def _regelbasierte_marken(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Fällt zurück auf die alte, reine Textregel (Zahl am Zeilenanfang oder nach Satzzeichen + 1-2
    Leerzeichen, gefolgt von einem Großbuchstaben) – für eine per OCR erkannte Textebene (siehe fraktur_ocr.py),
    die keine fetten Verszahlen im Schriftbild kennt, dort ist jedes Zeichen gleich gewichtet."""
    marken: list[tuple[int, int]] = []
    rest = text
    treffer = _VERS_ZEILENANFANG.match(rest)
    vers_am_anfang = None
    if treffer:
        vers_am_anfang = int(treffer.group(1))
        rest = rest[treffer.end():]
    bereinigt: list[str] = []
    mitten_marken: list[tuple[int, int]] = []
    letztes_ende = 0
    for mm in _VERS_MITTEN.finditer(rest):
        bereinigt.append(rest[letztes_ende:mm.start()])
        bereinigt.append(mm.group(1) + " ")
        mitten_marken.append((sum(len(t) for t in bereinigt), int(mm.group(2))))
        letztes_ende = mm.end()
    bereinigt.append(rest[letztes_ende:])
    rest = "".join(bereinigt)
    if vers_am_anfang is not None:
        marken.append((0, vers_am_anfang))
    marken.extend(mitten_marken)
    return rest, marken


def _koerpergroesse(spans: list[dict]) -> float:
    """Die mit Abstand häufigste Schriftgröße auf der Seite, nach Zeichenzahl gewichtet – das ist der
    Fließtext (Verszahlen, Fußnoten und Überschriften kommen auf viel weniger Zeichen)."""
    gewicht: dict[float, int] = {}
    for s in spans:
        n = len(s["text"].strip())
        if n:
            gewicht[s["size"]] = gewicht.get(s["size"], 0) + n
    return max(gewicht, key=gewicht.get) if gewicht else 8.0


def _zeile_aus_spans(spans: list[dict], koerpergroesse: float, regel_erlaubt: bool = True) -> _Zeile | None:
    """Baut eine Zeile aus ihren Spans: Fußnotenzeichen/-text (deutlich kleinere Schrift) fallen weg, eine
    Verszahl (etwas kleinere, FETTE Schrift) wird als Marke gemerkt statt in den sichtbaren Text übernommen."""
    zeile_hat_koerpertext = any(
        _KOERPER_MIN_ANTEIL <= (s["size"] / koerpergroesse if koerpergroesse else 1) <= _TITEL_ANTEIL
        for s in spans if s["text"].strip())

    if any(s["text"].strip() and koerpergroesse and s["size"] / koerpergroesse >= _BUCHTITEL_ANTEIL
           and _ist_fett(s["font"]) for s in spans):
        return _Zeile(text="", vers_marken=[], nur_kursiv=False, buchtitel=True)

    stuecke: list[str] = []
    marken: list[tuple[int, int]] = []
    doppel_marken: list[tuple[int, int, int]] = []
    pos = 0
    alles_kursiv = True
    irgendwas_gesehen = False
    for span in spans:
        text = span["text"]
        # Nach einer Ligatur steht in der PDF oft ein Leerzeichen mitten im Wort („Pﬁ ngsten“, „umﬂ ießt“).
        text = re.sub(r"([\ufb00-\ufb04]) (?=[a-zäöüß])", r"\1", text)
        for zeichen, ersatz in _LIGATUREN.items():
            text = text.replace(zeichen, ersatz)
        if not text.strip():
            continue
        anteil = span["size"] / koerpergroesse if koerpergroesse else 1
        if anteil > _TITEL_ANTEIL:
            continue
        if anteil < _FUSSNOTE_ANTEIL:
            # Ein Fußnotenzeichen ist immer nur EIN Zeichen (a, b, …), ein Kapitälchen-Rest sind mehrere
            # (z. B. "ERR" bei "HERR", auch kursiv – eine Psalm-Überschrift steht ganz in Kursivschrift, siehe
            # Modul-Docstring). Ein Fußnotenzeichen fällt immer weg; ein Kapitälchen-Rest nur dann, wenn die
            # Zeile daneben gar keinen normal großen Text hat (dann eine echte Fußnotenzeile, die komplett
            # wegfällt) – sonst bleibt er stehen.
            ist_fussnotenzeichen = len(text.strip()) <= 2
            if ist_fussnotenzeichen or not zeile_hat_koerpertext:
                continue
        irgendwas_gesehen = True
        if _VERSZAHL_MIN_ANTEIL <= anteil <= _VERSZAHL_MAX_ANTEIL and _ist_fett(span["font"]):
            doppel = re.fullmatch(r"\s*\[?\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\]?\s*", text)
            if doppel:
                # „[14,1]“: Kapitel UND Vers, im Druck in Klammern – die Zählung anderer Ausgaben (Hos 14,1 =
                # 13,16 in englischer Zählung). Ausgewertet in `_verse_bauen`.
                doppel_marken.append((pos, int(doppel.group(1)), int(doppel.group(2))))
                continue
            zahl_text = re.sub(r"\D", "", text)
            if zahl_text:
                if marken and marken[-1][0] == pos:
                    # Eine Verszahl in zwei Spans („1“ + „6“ = 16, z. B. Ps 104,16), dazwischen kein Text.
                    marken[-1] = (pos, int(f"{marken[-1][1]}{zahl_text}"))
                else:
                    marken.append((pos, int(zahl_text)))
            continue
        if not _ist_kursiv(span["font"]):
            alles_kursiv = False
        stuecke.append(text)
        pos += len(text)
    if not irgendwas_gesehen:
        return None
    text = "".join(stuecke)
    if not marken and regel_erlaubt:
        text, marken = _regelbasierte_marken(text)
    zeile = _Zeile(text=text, vers_marken=marken, nur_kursiv=alles_kursiv,
                   doppel_marken=doppel_marken if not (not marken and regel_erlaubt) else [])
    # Teil-Überschrift in Kapitälchen („DIE ZEIT DER PATRIARCHEN“: große Anfangsbuchstaben, der Rest in der
    # kleinen Schrift, die sonst als Fußnote wegfiele) – den ganzen Wortlaut so wie gedruckt merken.
    roh = "".join(sp["text"] for sp in spans)
    buchstaben = [c for c in roh if c.isalpha()]
    hat_klein = any(sp["text"].strip() and koerpergroesse and sp["size"] / koerpergroesse < _FUSSNOTE_ANTEIL
                    for sp in spans)
    if not marken and hat_klein and len(buchstaben) >= 3 and all(c.isupper() for c in buchstaben):
        zeile.kapitaelchen = re.sub(r"\s+", " ", roh).strip()
    return zeile


_KAPITELZAHL_HOEHE = (12.0, 20.0)   # die große Kapitelzahl ist eine gefüllte Grafik, ~15 pt hoch (2 Zeilen)
_KAPITELZAHL_BREITE = (3.0, 45.0)   # eine bis drei Ziffern
_PSALM = re.compile(r"^\s*Psalm\s+(\d{1,3})\s*$")
# „Kapitel 12 - 50“ bzw. „(Psalm 1 – 41)“ unter einer Teil-Überschrift in Kapitälchen
_TEIL_BEREICH = re.compile(r"^\s*\(?\s*(?:Kapitel|Kap\.|Psalm)\s*\d{1,3}(?:\s*(?:[-–]|bis)\s*\d{1,3})?\s*\)?\s*$")
_ABSATZ_LUECKE = 3.0                # pt mehr Abstand nach oben als normal = abgesetzte Zeile (Überschrift)


def _kapitelzahlen(page) -> list:
    """Die großen Kapitelzahlen am Kapitelanfang. Die Schlachter-PDF setzt sie nicht als Text, sondern als
    gefüllte Grafik (Umrisse der Ziffern, schwarz bzw. fast schwarz, etwa zwei Zeilen hoch) links vom ersten
    Wort von Vers 1. Die Ziffer selbst ist so nicht lesbar, ihre LAGE aber schon: die Zeile rechts daneben
    beginnt mit Vers 1."""
    rechtecke = []
    try:
        zeichnungen = page.get_drawings()
    except Exception:   # pragma: no cover – kaputte Grafik auf einer Seite darf das Einlesen nicht stoppen
        return []
    for z in zeichnungen:
        farbe = z.get("fill")
        r = z.get("rect")
        if not farbe or r is None or max(farbe) > 0.3 or r.y0 < _KOPF_Y:
            continue
        if _KAPITELZAHL_HOEHE[0] <= r.height <= _KAPITELZAHL_HOEHE[1] and \
                _KAPITELZAHL_BREITE[0] <= r.width <= _KAPITELZAHL_BREITE[1]:
            rechtecke.append(r)
    return rechtecke


def _seite_lesen(page) -> list[_Zeile]:
    """Die Körper-Zeilen dieser Seite – die obere Kopfzeile (Seitenzahl, Buch/Kapitel-Angabe) ausgeschlossen.
    Jede Zeile weiß außerdem, ob links neben ihr eine große Kapitelzahl steht (`kapitel_anfang`), ob sie eine
    Psalm-Überschrift ist und ob sie vom Text darüber abgesetzt ist (Zwischenüberschrift)."""
    d = page.get_text("dict")
    alle_spans = [sp for b in d["blocks"] for l in b.get("lines", []) for sp in l["spans"]]
    koerpergroesse = _koerpergroesse(alle_spans)
    kapitelzahlen = _kapitelzahlen(page)
    vergeben: set[int] = set()
    # Die alte Textregel für Verszahlen nur, wenn die Seite gar keine fetten Verszahlen hat (OCR-Text). Sonst
    # machte sie aus „12 Wasserquellen“ am Zeilenanfang eine Verszahl (2Mo 15,27 -> falsches Kapitel).
    hat_fette_marken = any(
        _ist_fett(sp["font"]) and re.fullmatch(r"\s*\d{1,3}\s*", sp["text"] or "")
        and _VERSZAHL_MIN_ANTEIL <= sp["size"] / koerpergroesse <= _VERSZAHL_MAX_ANTEIL
        for sp in alle_spans if koerpergroesse)

    roh: list[tuple[_Zeile, tuple]] = []
    titel_y: float | None = None
    for block in d["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            if not spans or line["bbox"][1] < _KOPF_Y:
                continue
            zeile = _zeile_aus_spans(spans, koerpergroesse, regel_erlaubt=not hat_fette_marken)
            if zeile is None:
                continue
            if zeile.buchtitel:
                titel_y = line["bbox"][1] if titel_y is None else min(titel_y, line["bbox"][1])
                continue
            roh.append((zeile, line["bbox"]))
    # Lesereihenfolge: linke Spalte von oben nach unten, dann rechte. Die PDF liefert die Spalten manchmal
    # vertauscht (z. B. die erste Seite von Jesaja: rechte Spalte zuerst).
    mitte = page.rect.width / 2
    roh.sort(key=lambda zb: (0 if zb[1][0] < mitte - 10 else 1, round(zb[1][1], 1), zb[1][0]))

    zeilen: list[_Zeile] = []
    hoehen: list[float] = []
    vorige_bbox = None
    for zeile, bbox in roh:
        x0, y0, _x1, _y1 = bbox
        if vorige_bbox is None or abs(x0 - vorige_bbox[0]) > 60 or y0 < vorige_bbox[1]:
            zeile.abgesetzt = True   # Anfang einer Spalte: gilt wie abgesetzt (oben steht nichts)
        else:
            zeile.abgesetzt = (y0 - vorige_bbox[3]) > _ABSATZ_LUECKE
        vorige_bbox = bbox
        for i, r in enumerate(kapitelzahlen):
            if i in vergeben:
                continue
            # Erste Zeile rechts neben der Grafik: beginnt kurz hinter ihr, oben etwa bündig.
            if r.x1 - 2 <= x0 <= r.x1 + 14 and r.y0 - 5 <= y0 <= r.y0 + 6:
                zeile.kapitel_anfang = True
                vergeben.add(i)
                break
        treffer = _PSALM.match(zeile.text) if zeile.nur_kursiv and not zeile.vers_marken else None
        if treffer:
            zeile.psalm_nummer = int(treffer.group(1))
        zeilen.append(zeile)
        hoehen.append(y0)
    if titel_y is not None:
        # Der Buchtitel steht in der Lesereihenfolge der PDF oft erst am Seitenende. Er gehört aber dorthin, wo
        # er gedruckt ist: Text darüber ist das Ende des vorigen Buches, Text darunter der Anfang dieses Buches.
        oben = [z for z, y in zip(zeilen, hoehen) if y < titel_y]
        unten = [z for z, y in zip(zeilen, hoehen) if y >= titel_y]
        zeilen = oben + [_Zeile(text="", vers_marken=[], nur_kursiv=False, buchtitel=True)] + unten
    return zeilen


@dataclass
class _Rohtext:
    text: str
    marken: list[tuple[int, int]]                       # (Stelle, Verszahl)
    ueberschriften: list[int]                           # Stellen verworfener Zwischenüberschriften
    kapitelanfaenge: list[tuple[int, int | None]]       # (Stelle, Kapitelnummer falls bekannt, z. B. Psalm)
    abschnitte: list[tuple[int, str | None, list[str]]]  # (Stelle, Überschrift, Parallelstellen)
    doppelmarken: list = field(default_factory=list)    # (Stelle, Kapitel, Vers) aus „[14,1]“


def _parallelstellen(zeile: str) -> list[str]:
    """„Mt 21,12; Joh 2,13-16“ -> ["Mt 21,12", "Joh 2,13-16"]; ein Stück ohne Buch (z. B. „6,44“ nach „Joh
    17,6“) bekommt das Buch davor, damit jede Stelle für sich nachschlagbar ist."""
    ergebnis: list[str] = []
    buch = None
    for teil in (t.strip() for t in zeile.split(";")):
        if not teil:
            continue
        treffer = _QUERVERWEIS_TEIL.match(teil)
        if treffer and find_book(treffer.group(1)) is not None:
            buch = treffer.group(1).strip()
            ergebnis.append(teil)
        elif buch and _QUERVERWEIS_FORTSETZUNG.match(teil):
            ergebnis.append(f"{buch} {teil}")
    return ergebnis


def _buchtext_bauen(seiten_zeilen: list[list[_Zeile]]) -> _Rohtext:
    """Baut den Fließtext eines Buches über alle seine Seiten, dazu die Verszahl-Marken (Stelle, Zahl), die
    sicheren Kapitelanfänge (große Kapitelzahl bzw. „Psalm N“), die Stellen aller verworfenen Zwischenüber-
    schriften (Rückfall-Kandidaten für eine Kapitelgrenze, siehe `_verse_bauen`) und die Abschnitte
    (Überschrift + Parallelstellen) – diese gehören zum Vers, der direkt danach beginnt."""
    stuecke: list[str] = []
    marken: list[tuple[int, int]] = []
    ueberschriften: list[int] = []
    kapitelanfaenge: list[tuple[int, int | None]] = []
    abschnitte: list[tuple[int, str | None, list[str]]] = []
    doppel: list[tuple[int, int, int]] = []
    pos = 0
    titel_gesehen = False
    nach_teil = False   # direkt nach einer Teil-Überschrift: die nächste kursive Zeile ist eine Überschrift
    for zeilen in seiten_zeilen:
        i = 0
        while i < len(zeilen):
            zeile = zeilen[i]
            if i > 0 and zeilen[i - 1] is not zeile and not (zeilen[i - 1].kapitaelchen or _TEIL_BEREICH.match(zeilen[i - 1].text)):
                nach_teil = False
            if zeile.buchtitel:
                if titel_gesehen and pos > 0:
                    # Der Titel des NÄCHSTEN Buches: hier endet dieses Buch (auch wenn der Seitenindex das
                    # nächste Buch eine Seite zu spät beginnen lässt).
                    return _Rohtext("".join(stuecke), marken, ueberschriften, kapitelanfaenge, abschnitte, doppel)
                # Titel dieses Buches: was davor steht, ist das Ende des vorigen Buches (Seitenindex eine Seite
                # zu früh) – weg damit.
                stuecke, marken, ueberschriften, kapitelanfaenge, abschnitte, doppel = [], [], [], [], [], []
                pos = 0
                titel_gesehen = True
                i += 1
                continue
            if zeile.leer:
                i += 1
                continue
            if zeile.psalm_nummer is not None:
                kapitelanfaenge.append((pos + (1 if stuecke else 0), zeile.psalm_nummer))
                i += 1
                continue
            if zeile.kapitaelchen is not None or _TEIL_BEREICH.match(zeile.text):
                # Teil-Überschrift: Zeilen in Kapitälchen, darunter „Kapitel 12 - 50“. Kein Verstext; sie gehört
                # als Überschrift zum nächsten Vers. Nur zusammen mit der Bereichszeile (sonst könnte es eine
                # Verszeile sein, die zufällig nur „HERR“ enthält).
                ende = i
                while ende < len(zeilen) and zeilen[ende].kapitaelchen is not None:
                    ende += 1
                titel = " ".join(z.kapitaelchen for z in zeilen[i:ende])
                folgt = zeilen[ende] if ende < len(zeilen) else None
                if folgt is not None and _TEIL_BEREICH.match(folgt.text):
                    bereich = re.sub(r"\s+", " ", folgt.text.strip().strip("()"))
                    abschnitte.append((pos, f"{titel} ({bereich})" if titel else bereich, []))
                    ende += 1
                elif titel and folgt is not None and not folgt.vers_marken and _ist_querverweis_zeile(folgt.text):
                    abschnitte.append((pos, titel, _parallelstellen(folgt.text)))   # z. B. „Mt 24 u. 25; Lk 21,5-37“
                    ende += 1
                elif len(titel.split()) >= 3:
                    abschnitte.append((pos, titel, []))   # drei Wörter in Kapitälchen sind nie Verstext
                else:
                    ende = -1
                if ende >= 0:
                    ueberschriften.append(pos)
                    nach_teil = True
                    i = ende
                    continue
            ist_ueberschrift = zeile.nur_kursiv and not zeile.vers_marken
            if ist_ueberschrift:
                # Eine Zwischenüberschrift ist manchmal zweizeilig (eine Art Augenbraue über der eigentlichen
                # Überschrift, z. B. "Jesus und Nikodemus." + "Die Notwendigkeit der Wiedergeburt") – jede
                # weitere, ebenfalls rein kursive Zeile gehört noch dazu.
                ende = i + 1
                while (ende < len(zeilen) and zeilen[ende].nur_kursiv and not zeilen[ende].vers_marken
                       and zeilen[ende].psalm_nummer is None):
                    ende += 1
                titel = " ".join(z.text.strip() for z in zeilen[i:ende])
                bibelstellenzeile = zeilen[ende] if ende < len(zeilen) else None
                if (bibelstellenzeile is not None and not bibelstellenzeile.vers_marken
                        and _ist_querverweis_zeile(bibelstellenzeile.text)):
                    # Die ganze Überschrift + die Bibelstellen-Zeile darunter verwerfen (kein Verstext), die
                    # Stelle davor als Kandidat merken – ob daraus wirklich eine Kapitelgrenze wird, entscheidet
                    # erst `_verse_bauen` anhand der nächsten Verszahl.
                    ueberschriften.append(pos)
                    abschnitte.append((pos, titel, _parallelstellen(bibelstellenzeile.text)))
                    i = ende + 1
                    continue
                naechste = zeilen[ende] if ende < len(zeilen) else None
                if (zeile.abgesetzt or nach_teil) and naechste is not None and (naechste.abgesetzt or naechste.kapitel_anfang
                                                                 or naechste.vers_marken):
                    # Überschrift ohne Bibelstellen: abgesetzt vom Text darüber, und danach beginnt etwas Neues
                    # (Vers, Kapitel oder wieder abgesetzt). Eine kursive Psalm-Angabe wie „Ein Psalm Davids.“
                    # steht dagegen direkt unter Vers 1 (nicht abgesetzt) und bleibt Verstext.
                    ueberschriften.append(pos)
                    abschnitte.append((pos, titel, []))
                    i = ende
                    continue
            if not zeile.vers_marken and _ist_querverweis_zeile(zeile.text):
                abschnitte.append((pos, None, _parallelstellen(zeile.text)))
                i += 1
                continue
            if (stuecke and not zeile.kapitel_anfang and stuecke[-1].endswith("-")
                    and zeile.text[:1].islower()):
                stuecke[-1] = stuecke[-1][:-1]
                pos -= 1
                trenner = ""
            else:
                trenner = " " if stuecke else ""
            if zeile.kapitel_anfang:
                kapitelanfaenge.append((pos + len(trenner), None))
            if zeile.vers_marken:
                marken.extend((pos + len(trenner) + stelle, zahl) for stelle, zahl in zeile.vers_marken)
            doppel.extend((pos + len(trenner) + stelle, k, v) for stelle, k, v in zeile.doppel_marken)
            stueck = trenner + zeile.text
            stuecke.append(stueck)
            pos += len(stueck)
            i += 1
    return _Rohtext("".join(stuecke), marken, ueberschriften, kapitelanfaenge, abschnitte, doppel)


def _verse_aus_marken(text: str, marken: list[tuple[int, int]], ueberschriften: list[int]) -> list[tuple[int, int, str]]:
    """Alte Schnittstelle (nur Verszahlen und Überschriften, keine Kapitelzahlen) – für Tests und Aufrufer,
    die nur das brauchen."""
    return _verse_bauen(_Rohtext(text, marken, ueberschriften, [], []))[0]


def _verse_bauen(roh: _Rohtext) -> tuple[list[tuple[int, int, str]], list[str]]:
    """[(kapitel, vers, text), ...] und Hinweise für die Prüfliste.

    Kapitelgrenzen, in dieser Reihenfolge:
    1. Sicher: die große Kapitelzahl (bzw. „Psalm N“) – Vers 1 beginnt GENAU dort. Sie zählt nur, wenn die
       nächste Verszahl danach 1 oder 2 ist oder zurückspringt (sonst war es keine Kapitelzahl, sondern eine
       andere Grafik, z. B. eine Zierlinie).
       Text vor dem allerersten Kapitelanfang eines Buches (Einleitung, Teil-Überschriften) fällt weg.
    2. Rückfall: die Verszahl springt zurück, ohne dass eine Kapitelzahl erkannt wurde. Dann trennt die letzte
       verworfene Zwischenüberschrift davor Vers 1 vom vorigen Kapitel; gibt es keine, hängt Vers 1 am letzten
       Vers des vorigen Kapitels (Hinweis für die Prüfliste, die Gegenprüfung im Dienst trennt ihn ggf.)."""
    text, ueberschriften = roh.text, sorted(roh.ueberschriften)
    ereignisse = sorted([(p, 0, n) for p, n in roh.kapitelanfaenge] + [(p, 1, n) for p, n in roh.marken]
                        + [(p, 2, (k, v)) for p, k, v in roh.doppelmarken])
    hinweise: list[str] = []
    ergebnisse: list[tuple[int, int, str]] = []

    def ausgeben(kapitel: int, vers: int, stueck: str) -> None:
        stueck = stueck.strip()
        if not stueck:
            return
        if ergebnisse and ergebnisse[-1][:2] == (kapitel, vers):
            k, v, t = ergebnisse[-1]
            ergebnisse[-1] = (k, v, f"{t} {stueck}")
        else:
            ergebnisse.append((kapitel, vers, stueck))

    kapitel = 1
    letzte_nummer = 1   # Vers 1 ist (außer in den Psalmen) nie selbst nummeriert
    start = 0
    begonnen = False    # schon ein Kapitelanfang oder eine Verszahl gesehen?
    explizit = False    # Kapitel wurde über eine Klammerzahl „[14,1]“ begonnen, noch kein Vers 2
    for i, (stelle, art, nummer) in enumerate(ereignisse):
        if art == 2:   # Klammerzahl „[K,V]“ (Zählung anderer Ausgaben)
            k, v = nummer
            if begonnen and k == kapitel + 1 and v == 1:
                # Vers 1 des nächsten Kapitels steht im Druck noch VOR der großen Kapitelzahl (Hos 14,1 =
                # 13,16 in englischer Zählung). Die Klammerzahl markiert ihn genau.
                ausgeben(kapitel, letzte_nummer, text[start:stelle])
                hinweise.append(f"Kapitel {k}: Vers 1 über die Klammerzahl [{k},{v}] erkannt, er steht im Druck "
                                f"vor der Kapitelzahl (in anderen Ausgaben {kapitel},{letzte_nummer + 1}; Text "
                                f"vollständig, nur andere Zählung)")
                kapitel, letzte_nummer, start, explizit = k, 1, stelle, True
            else:
                hinweise.append(f"Klammerzahl [{k},{v}] im Druck (Zählung anderer Ausgaben) bei {kapitel},"
                                f"{letzte_nummer}: hier gilt die Hauptzählung, Text bleibt dort")
            continue
        if art == 0:   # Kapitelanfang
            if explizit and nummer is None:
                explizit = False   # die Kapitelzahl zum schon begonnenen Kapitel (nach „[14,1]“)
                continue
            naechste = next((n for _p, a, n in ereignisse[i + 1:] if a == 1), None)
            if naechste is not None and naechste > 2 and naechste >= letzte_nummer and nummer is None:
                hinweise.append(f"Kapitelzahl-Grafik ohne Vers 1/2 danach übergangen (nach {kapitel},{letzte_nummer})")
                continue
            if begonnen:
                ausgeben(kapitel, letzte_nummer, text[start:stelle])
                kapitel = nummer if nummer is not None else kapitel + 1
            else:
                kapitel = nummer if nummer is not None else 1
            begonnen = True
            letzte_nummer = 1
            start = stelle
            continue
        explizit = False
        ist_sprung = nummer >= letzte_nummer and nummer > letzte_nummer + _UNPLAUSIBLER_SPRUNG
        if ist_sprung:
            continue   # keine Versgrenze, sondern z. B. eine Jahreszahl mitten im Vers – Text läuft weiter
        if nummer < letzte_nummer and nummer > 2 and roh.kapitelanfaenge:
            # Ein Kapitel beginnt mit Vers 2 als erster Zahl. Springt die Zahl auf 3 oder mehr zurück, obwohl das
            # Buch Kapitelzahlen hat, ist es keine Kapitelgrenze (z. B. eine fett gedruckte Zahl in einer Liste).
            hinweise.append(f"Verszahl {nummer} nach {kapitel},{letzte_nummer} übergangen (kein Kapitelanfang)")
            continue
        if nummer < letzte_nummer:
            # Neues Kapitel ohne erkannte Kapitelzahl (Rückfall, siehe Docstring).
            kandidat = next((u for u in reversed(ueberschriften) if start <= u <= stelle), None)
            if kandidat is not None:
                ausgeben(kapitel, letzte_nummer, text[start:kandidat])
                kapitel += 1
                ausgeben(kapitel, 1, text[kandidat:stelle])
            else:
                ausgeben(kapitel, letzte_nummer, text[start:stelle])
                kapitel += 1
                hinweise.append(f"Kapitel {kapitel}: kein Kapitelanfang erkannt, Vers 1 hängt an {kapitel - 1},{letzte_nummer}")
            letzte_nummer = nummer
            start = stelle
            begonnen = True
            continue
        ausgeben(kapitel, letzte_nummer, text[start:stelle])
        letzte_nummer = nummer
        start = stelle
        begonnen = True
    ausgeben(kapitel, letzte_nummer, text[start:])
    return ergebnisse, hinweise


def _abschnitte_zuordnen(roh: _Rohtext, verse_mit_start: list[tuple[int, int, int]]) -> dict:
    """Ordnet jeden Abschnitt (Überschrift/Parallelstellen) dem ersten Vers zu, der an oder nach ihm beginnt."""
    ergebnis: dict[tuple[int, int], tuple[str | None, list[str]]] = {}
    for stelle, titel, stellen in roh.abschnitte:
        ziel = next(((k, v) for s, k, v in verse_mit_start if s >= stelle), None)
        if ziel is None:
            continue
        alt_titel, alt_stellen = ergebnis.get(ziel, (None, []))
        zusammen = " – ".join(t for t in (alt_titel, titel) if t) or None
        ergebnis[ziel] = (zusammen, alt_stellen + stellen)
    return ergebnis


def _seitenkennung(page) -> str:
    """Inhalt einer Seite ohne Kopfzeile – gleiche Kennung heißt: die Seite steht doppelt in der PDF."""
    teile = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            if line["bbox"][1] >= _KOPF_Y:
                teile.append("".join(sp["text"] for sp in line["spans"]))
    return hashlib.md5("\n".join(teile).encode("utf-8")).hexdigest()


class PyMuPdfVerseExtractor(VerseExtractor):
    def __init__(self):
        self._doppelte: tuple[str, set[int]] | None = None   # (Kennung der PDF, doppelte Seiten 0-basiert)

    def _doppelte_seiten(self, dokument, pdf_bytes: bytes) -> set[int]:
        """Seiten, die schon einmal (früher) in der Datei stehen. Die hinterlegte Schlachter-PDF hat 21 solche
        Seiten (2. Korinther einmal ganz doppelt, Teile von Philipper bis 1. Thessalonicher) – ohne diese
        Prüfung landete z. B. der 2. Korinther noch einmal im Galaterbrief."""
        kennung = hashlib.md5(pdf_bytes).hexdigest()
        if self._doppelte is not None and self._doppelte[0] == kennung:
            return self._doppelte[1]
        gesehen: set[str] = set()
        doppelt: set[int] = set()
        for i in range(len(dokument)):
            h = _seitenkennung(dokument[i])
            if h in gesehen:
                doppelt.add(i)
            gesehen.add(h)
        self._doppelte = (kennung, doppelt)
        return doppelt

    def buch_lesen(self, pdf_bytes: bytes, von_seite: int, bis_seite: int | None) -> Buchtext:
        """`von_seite`/`bis_seite` sind 1-basierte PDF-Seiten (bis_seite inklusive, None = bis zum Ende)."""
        import pymupdf
        dokument = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        ende = bis_seite if bis_seite is not None else len(dokument)
        doppelt = self._doppelte_seiten(dokument, pdf_bytes)
        seiten = [i for i in range(von_seite - 1, min(ende, len(dokument))) if i not in doppelt]
        roh = _buchtext_bauen([_seite_lesen(dokument[i]) for i in seiten])
        verse, hinweise = _verse_bauen(roh)
        # Startstellen der Verse für die Zuordnung der Abschnitte: über die Ereignisse nachrechnen ist
        # aufwendig; der Text eines Verses steht genau einmal im Buchtext, also reicht die Suche ab der
        # letzten Fundstelle.
        starts: list[tuple[int, int, int]] = []
        ab = 0
        for k, v, t in verse:
            fund = roh.text.find(t[:40], ab)
            if fund >= 0:
                starts.append((fund, k, v))
                ab = fund + 1
        abschnitte = _abschnitte_zuordnen(roh, starts)
        # Ein übersprungenes Fußnotenzeichen lässt manchmal zwei Leerzeichen stehen (eins davor, eins danach).
        return Buchtext([(k, v, re.sub(r" {2,}", " ", t)) for k, v, t in verse], abschnitte, hinweise)

    def buch_verse(self, pdf_bytes: bytes, von_seite: int, bis_seite: int | None) -> list[tuple[int, int, str]]:
        return self.buch_lesen(pdf_bytes, von_seite, bis_seite).verse
