"""Anwendungsfälle. Kennen nur Domäne und Ports."""
import re

from bibel_app.application.ports import (BibeltextQuelle, DateiSpeicher, IndexRepository, PdfText, Texterkennung,
                                   VersRepository, VerseExtractor, VerweisRepository)
from bibel_app.domain.bible import BOOKS, Stelle, find_book, parse_ref, parse_stelle
from bibel_app.domain.errors import InvalidInput, NotFound
from bibel_app.domain.gegenpruefung import eintrag, gegenpruefen
from bibel_app.domain.models import Bibelindex, Buchseite, Vers, Verweis, kontextsatz


class BibelService:
    def __init__(self, index_repo: IndexRepository, dateien: DateiSpeicher, text: PdfText,
                 verse_repo: VersRepository | None = None, extractor: VerseExtractor | None = None,
                 verweis_repo: VerweisRepository | None = None, texterkennung: Texterkennung | None = None,
                 quelle: BibeltextQuelle | None = None):
        self.index_repo = index_repo
        self.dateien = dateien
        self.text = text
        self.verse_repo = verse_repo
        self.extractor = extractor
        self.verweis_repo = verweis_repo
        self.texterkennung = texterkennung
        # Woher der Bibeltext zum Lesen/Suchen kommt (Port BibeltextQuelle). Ohne eigene Angabe: die aus der
        # PDF gelesenen Verse. Einlesen aus der PDF schreibt immer nach `verse_repo`.
        self.quelle = quelle if quelle is not None else verse_repo

    def index(self) -> Bibelindex:
        gespeichert = self.index_repo.get()
        if gespeichert is None:
            return Bibelindex(buchseiten=[Buchseite(buch_index=i) for i in range(len(BOOKS))])
        # Fehlende Bücher ergänzen (z. B. nach Erweiterung der Buchliste) – nie welche verlieren.
        vorhanden = {b.buch_index for b in gespeichert.buchseiten}
        gespeichert.buchseiten += [Buchseite(buch_index=i) for i in range(len(BOOKS)) if i not in vorhanden]
        return gespeichert

    def hochladen(self, dateiname: str, inhalt: bytes) -> Bibelindex:
        """Speichert die Datei. Hat sie noch keine eigene Textebene (ein gescanntes Faksimile, z. B. in
        Fraktur, siehe fraktur_ocr.py), kann die Seiten-Erkennung hier noch nicht ansetzen – das holt
        `nach_dem_hochladen_im_hintergrund` zusammen mit der Texterkennung nach. Sonst erkennt sie wie bisher
        gleich die Buch-Seiten (einige Sekunden); das Herauslesen der Verse selbst dauert bei einer ganzen
        Bibel 1-2 Minuten – zu lang für eine Antwort auf diesen Aufruf (Proxy-Timeouts), der Adapter (api.py)
        stößt `nach_dem_hochladen_im_hintergrund` darum immer separat an, nicht blockierend."""
        if not inhalt:
            raise InvalidInput("Die Datei ist leer.")
        self.dateien.speichere(inhalt)
        if self.texterkennung is not None and self.texterkennung.noetig(inhalt):
            index = Bibelindex(buchseiten=[Buchseite(buch_index=i) for i in range(len(BOOKS))], dateiname=dateiname)
        else:
            erkannt = self.text.buchseiten_erkennen(inhalt)
            index = Bibelindex(
                buchseiten=[Buchseite(buch_index=i, seite=erkannt.get(i), erkannt=i in erkannt) for i in range(len(BOOKS))],
                dateiname=dateiname)
        self.index_repo.save(index)
        return index

    def nach_dem_hochladen_im_hintergrund(self) -> None:
        """Läuft nach jedem Hochladen im Hintergrund (siehe `hochladen`): fehlt noch eine Textebene, zuerst
        die Texterkennung und danach die Seiten-Erkennung, die beim Hochladen selbst deswegen übersprungen
        wurde – in jedem Fall abschließend die Verse."""
        if self.texterkennung is not None:
            inhalt = self.dateien.lies()
            if inhalt is not None and self.texterkennung.noetig(inhalt):
                erkannt_pdf = self.texterkennung.erkennen(inhalt)
                self.dateien.speichere(erkannt_pdf)
                erkannt = self.text.buchseiten_erkennen(erkannt_pdf)
                index = Bibelindex(
                    buchseiten=[Buchseite(buch_index=i, seite=erkannt.get(i), erkannt=i in erkannt) for i in range(len(BOOKS))],
                    dateiname=self.index().dateiname)
                self.index_repo.save(index)
        self.verse_im_hintergrund_einlesen()

    def verse_im_hintergrund_einlesen(self) -> None:
        """Liest die Verse aus der zuletzt hochgeladenen Datei heraus und speichert sie. Läuft über die
        gespeicherte Datei und den gespeicherten Index, nicht über frisch hochgeladene Bytes, damit der
        Aufrufer nichts durchreichen muss."""
        if self.extractor is None or self.verse_repo is None:
            return
        inhalt = self.dateien.lies()
        if inhalt is None:
            return
        verse, pruef = self._alle_verse_lesen(inhalt, self.index())
        verse, gegen = gegenpruefen(verse)
        self.verse_repo.ersetze_alle(verse)
        self.verse_repo.speichere_pruefliste(pruef + gegen)

    def _alle_verse_lesen(self, inhalt: bytes, index: Bibelindex) -> tuple[list[Vers], list[dict]]:
        """Baut das ganze Bibel-Gerüst mit Versen – nur für Bücher, deren Startseite bekannt ist (siehe
        `buchseiten_erkennen`); ohne Seite kein Buchbereich, also kein Versuch. Der Bereich reicht eine Seite
        über den Anfang des nächsten Buches hinaus: der Seitenindex liegt manchmal eine Seite daneben, die
        genaue Buchgrenze findet der Adapter am Buchtitel (siehe verse_extractor.py)."""
        verse: list[Vers] = []
        pruef: list[dict] = []
        for buchseite in sorted(index.buchseiten, key=lambda b: b.buch_index):
            if buchseite.seite is None:
                continue
            bis = self._naechste_startseite(index, buchseite.buch_index)
            ende = (bis + 1) if bis is not None else None
            buch = self.extractor.buch_lesen(inhalt, buchseite.seite, ende)
            for hinweis in buch.hinweise:
                pruef.append(eintrag(buchseite.buch_index, None, None, "einlesen", hinweis))
            for kapitel, vers_nr, vers_text in buch.verse:
                stelle_id = Stelle(buchseite.buch_index, kapitel, vers_nr).format()
                titel, stellen = buch.abschnitte.get((kapitel, vers_nr), (None, []))
                verse.append(Vers(buch_index=buchseite.buch_index, kapitel=kapitel, vers=vers_nr, text=vers_text,
                                  id=stelle_id, ueberschrift=titel, parallelstellen=list(stellen)))
        return verse, pruef

    def seite_setzen(self, buch_index: int, seite: int | None) -> Bibelindex:
        if not 0 <= buch_index < len(BOOKS):
            raise InvalidInput("Dieses Buch kenne ich nicht.")
        if seite is not None and seite < 1:
            raise InvalidInput("Die Seite beginnt bei 1.")
        idx = self.index()
        bestehend = idx.seite_von(buch_index)
        bestehend.seite, bestehend.erkannt = seite, False
        self.index_repo.save(idx)
        return idx

    def datei(self) -> bytes | None:
        return self.dateien.lies()

    def hat_verse(self) -> bool:
        return self.quelle.hat_verse() if self.quelle else False

    def stelle(self, text: str) -> dict:
        """Löst eine Bibelstelle (z. B. 'Joh 3,16') zur Seite im hinterlegten PDF auf. Kapitel 1 eines Buches
        liegt genau auf dessen Startseite (`genau`); alle anderen Kapitel sind proportional zwischen dieser
        und der Startseite des nächsten Buches verteilt – nah dran, aber kein Versprechen auf die exakte
        Seite (siehe Entscheidungen)."""
        ref = parse_ref(text)
        buch = BOOKS[ref.book]
        idx = self.index()
        start = idx.seite_von(ref.book)
        if start is None or start.seite is None:
            raise NotFound(f"Für {buch.name} ist noch keine Seite hinterlegt.")
        seite = start.seite
        genau = ref.chapter == 1
        if not genau:
            naechste = self._naechste_startseite(idx, ref.book)
            if naechste is not None and buch.chapters > 1:
                anteil = (ref.chapter - 1) / buch.chapters
                seite = start.seite + round(anteil * (naechste - start.seite))
        return {"buch": buch.short, "name": buch.name, "kapitel": ref.chapter, "seite": seite, "genau": genau}

    def nachschlagen(self, text: str) -> dict:
        """Löst eine frei eingegebene Bibelstelle ('Joh 3,16') zum Lesen auf: das ganze Kapitel mit Verstext
        (siehe `kapitel`), dazu `markiert` – der angefragte Vers zum Hervorheben in der Oberfläche, None wenn
        nur das Kapitel genannt wurde. Zeigt den Text selbst, keine PDF-Seite (siehe `stelle`, das weiterhin
        für den Seiten-Link aus dem Register gebraucht wird)."""
        ref = parse_ref(text)
        ergebnis = self.kapitel(BOOKS[ref.book].short, ref.chapter)
        ergebnis["markiert"] = ref.verse
        ergebnis["bereich"] = None
        if ref.verse is not None:
            # „1Mo 12,1-3“ -> Verse 1 bis 3; ein Bereich über das Kapitel hinaus („Joh 3,16-4,2“) endet hier am
            # Kapitelende (der Leser blättert weiter).
            bis = ref.verse
            m = re.search(r"[-–—]\s*(\d+)(?:\s*[,:]\s*(\d+))?\s*(?:ff?\.?)?\s*$", text or "")
            if m:
                bis = 999 if m.group(2) else int(m.group(1))
            letzter = ergebnis["verse"][-1]["vers"] if ergebnis["verse"] else ref.verse
            ergebnis["bereich"] = {"von": ref.verse, "bis": max(ref.verse, min(bis, letzter))}
        return ergebnis

    def kapitel(self, buch_kurz: str, kapitel: int) -> dict:
        """Der Verstext eines Kapitels, falls schon herausgelesen (siehe `hochladen`)."""
        buch = find_book(buch_kurz)
        if buch is None:
            raise InvalidInput(f"Das Bibelbuch „{buch_kurz}“ kenne ich nicht.")
        if not 1 <= kapitel <= buch.chapters:
            raise InvalidInput(f"{buch.name} hat nur {buch.chapters} Kapitel.")
        verse = self.quelle.kapitel(buch.index, kapitel) if self.quelle else []
        return {"buch": buch.short, "name": buch.name, "kapitel": kapitel, "kapitel_gesamt": buch.chapters,
                "quelle": self.quelle_name(), "verse": [self._vers_out(v) for v in verse]}

    @staticmethod
    def _vers_out(v: Vers) -> dict:
        d = {"id": v.id, "vers": v.vers, "text": v.text}
        if v.ueberschrift:
            d["ueberschrift"] = v.ueberschrift
        if v.parallelstellen:
            d["parallelstellen"] = v.parallelstellen
        return d

    def quelle_name(self) -> str:
        return self.quelle.quelle_name() if self.quelle else ""

    def pruefliste(self) -> list[dict]:
        """Stellen, die beim Einlesen nicht eindeutig zu lösen waren (Gegenprüfung, siehe gegenpruefung.py)."""
        return self.quelle.pruefliste() if self.quelle else []

    def abdeckung(self) -> dict:
        """Wie vollständig ist der Bibeltext? Bücher, Kapitel, Verse, dazu was fehlt – zur Kontrolle, dass die
        Suche wirklich über die ganze Bibel läuft."""
        verse = self.quelle.alle() if self.quelle else []
        kapitel = {(v.buch_index, v.kapitel) for v in verse}
        buecher = {v.buch_index for v in verse}
        return {"quelle": self.quelle_name(), "buecher": len(buecher), "buecher_soll": len(BOOKS),
                "kapitel": len(kapitel), "kapitel_soll": sum(b.chapters for b in BOOKS), "verse": len(verse),
                "fehlende_buecher": [b.short for b in BOOKS if b.index not in buecher],
                "kapitel_ohne_vers1": len(kapitel - {(v.buch_index, v.kapitel) for v in verse if v.vers == 1}),
                "pruefliste": len(self.pruefliste())}

    def wort(self, stelle_text: str) -> dict:
        """Löst eine Wort-genaue Stelle ('Joh.3.16.5') zum einzelnen Wort auf, samt dem ganzen Vers als
        Zusammenhang. Ohne Wort-Teil ('Joh.3.16') ist das Ergebnis derselbe Vers, nur ohne `wort`."""
        stelle = parse_stelle(stelle_text)
        if self.quelle is None:
            raise NotFound("Es sind noch keine Verse eingelesen.")
        vers = self.quelle.vers(stelle.book, stelle.chapter, stelle.verse)
        if vers is None:
            raise NotFound(f"Für {stelle.format()} ist noch kein Vers eingelesen.")
        wort_text = None
        if stelle.word is not None:
            wort_text = vers.wort(stelle.word)
            if wort_text is None:
                raise InvalidInput(f"{vers.id} hat nur {len(vers.woerter())} Wörter.")
        return {"stelle": stelle.format(), "vers_id": vers.id, "vers_text": vers.text, "wort": wort_text}

    def suche(self, wort: str, limit: int | None = None) -> list[dict]:
        """Konkordanz: durchsucht den Verstext aller Bücher/Kapitel nach `wort` (Teilstring, Groß/Klein egal)
        und liefert die Fundstellen – kanonische Stelle, Buch, Kapitel/Vers, dazu der umgebende Satz als
        Kontext (`kontextsatz`). Einfache Teilstring-Suche reicht fürs Erste, keine Volltextsuch-Engine nötig
        (siehe Projektnotizen, Arbeitspaket B). Seit 2026-11-16 ohne feste Grenze über die ganze Bibel (vorher
        200 – bei häufigen Wörtern endete die Suche dann schon in den ersten Büchern); `limit` nur als Schutz."""
        if not (wort or "").strip():
            raise InvalidInput("Das Suchwort darf nicht leer sein.")
        if self.quelle is None:
            return []
        nadel = wort.strip().lower()
        treffer = []
        for v in self.quelle.alle():
            if nadel in v.text.lower():
                treffer.append({"stelle": v.id, "buch": BOOKS[v.buch_index].short, "name": BOOKS[v.buch_index].name,
                                "kapitel": v.kapitel, "vers": v.vers, "kontext": kontextsatz(v.text, nadel)})
                if limit and len(treffer) >= limit:
                    break
        return treffer

    # Verweise: irgendetwas in der App zeigt auf eine Bibelstelle (Vers oder Wort) – der generische
    # Anknüpfungspunkt, siehe domain/models.py.
    def verweis_anlegen(self, stelle_text: str, art: str, referenz: str, titel: str | None) -> Verweis:
        if self.verweis_repo is None:
            raise InvalidInput("Verweise sind gerade nicht verfügbar.")
        stelle = parse_stelle(stelle_text)   # wirft InvalidInput, wenn die Stelle nicht stimmt
        if not (art or "").strip():
            raise InvalidInput("Die Art des Verweises darf nicht leer sein.")
        if not (referenz or "").strip():
            raise InvalidInput("Die Referenz darf nicht leer sein.")
        verweis = Verweis(stelle=stelle.format(), art=art.strip(), referenz=referenz.strip(),
                          titel=(titel or "").strip() or None)
        self.verweis_repo.speichere(verweis)
        return verweis

    def verweise_zu(self, stelle_text: str) -> list[Verweis]:
        if self.verweis_repo is None:
            return []
        stelle = parse_stelle(stelle_text)
        return self.verweis_repo.zu_stelle(stelle.format())

    def verweis_loeschen(self, verweis_id: str) -> None:
        if self.verweis_repo is not None:
            self.verweis_repo.loesche(verweis_id)

    def _naechste_startseite(self, idx: Bibelindex, buch_index: int) -> int | None:
        for i in range(buch_index + 1, len(BOOKS)):
            b = idx.seite_von(i)
            if b and b.seite is not None:
                return b.seite
        return None
