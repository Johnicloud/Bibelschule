"""Anwendungsfälle. Kennen nur Domäne und Ports."""
import json
import logging
import threading
import unicodedata
from datetime import date

from skripte_app.application.ports import BildWandler, DateiLeser, DateiSpeicher, SkriptRepository, Texterkennung
from skripte_app.domain.dateitypen import UMZUWANDELN, art, endung
from skripte_app.domain.druckbogen import karten_aus_druckbogen
from skripte_app.domain.errors import InvalidInput, NotFound
from skripte_app.domain.fragen import fragen_erkennen
from skripte_app.domain.qualitaet import UNSICHER_UNTER, seitenqualitaet
from skripte_app.domain.suche import finde, suchwoerter
from skripte_app.domain.models import Skript

BEREICH_MAX = 8 * 1024 * 1024   # größtes Stück pro Antwort beim Spulen
MAX_BYTES = 200 * 1024 * 1024   # 200 MB: genug für ein Skript, schützt vor versehentlich riesigen Uploads


def _sauberer_name(name: str) -> str:
    """Ohne unsichtbare Formatzeichen (z. B. die Links-nach-rechts-Marke, die beim Kopieren eines Dateinamens mitkommt)
    und ohne Pfadanteile oder Zeilenumbrüche."""
    name = "".join(z for z in (name or "") if unicodedata.category(z) not in ("Cf", "Cc"))
    return name.replace("/", "-").replace("\\", "-").strip()


def _mit_endung(neu: str, alt: str) -> str:
    """Der neue Name behält die Endung des alten (sie entscheidet über Anzeige und Auslesen)."""
    endung = alt.rsplit(".", 1)[-1] if "." in alt else ""
    return f"{neu}.{endung}" if endung and not neu.lower().endswith("." + endung.lower()) else neu


def _text_key(skript_id: str) -> str:
    return f"{skript_id}.text"


def _seiten_key(skript_id: str) -> str:
    return f"{skript_id}.seiten"


class SkriptService:
    def __init__(self, repo: SkriptRepository, dateien: DateiSpeicher, leser: DateiLeser | None = None,
                 erkennung: Texterkennung | None = None, bilder: BildWandler | None = None):
        self.repo = repo
        self.dateien = dateien
        self.leser = leser
        self.erkennung = erkennung
        self.bilder = bilder
        self._laufend: set[str] = set()       # Texterkennung läuft gerade (nur im Speicher: nach Neustart ist sie ohnehin weg)
        self._fehler: dict[str, str] = {}

    def _skript(self, skript_id: str) -> Skript:
        skript = self.repo.get(skript_id)
        if skript is None:
            raise NotFound("Skript nicht gefunden.")
        return skript

    def upload(self, subject_id: str, dateiname: str, content_type: str | None, inhalt: bytes,
               wunschname: str | None = None) -> Skript:
        """`wunschname`: ein anderer Name als der der Datei (die Endung der Datei bleibt)."""
        dateiname = _sauberer_name(dateiname)
        if not dateiname:
            raise InvalidInput("Der Dateiname darf nicht leer sein.")
        if endung(dateiname) in UMZUWANDELN:      # iPhone-Foto (HEIC) -> JPEG, damit es sich anzeigen und lesen lässt
            if self.bilder is None:
                raise InvalidInput("HEIC-Fotos kann ich hier nicht umwandeln.")
            inhalt = self.bilder.zu_jpeg(inhalt)
            dateiname = dateiname.rsplit(".", 1)[0] + ".jpg"
            content_type = "image/jpeg"
        if _sauberer_name(wunschname or ""):
            dateiname = _mit_endung(_sauberer_name(wunschname), dateiname)
        if len(inhalt) > MAX_BYTES:
            raise InvalidInput("Die Datei ist zu groß (maximal 200 MB).")
        skript = Skript(subject_id=subject_id, dateiname=dateiname,
                         content_type=content_type or "application/octet-stream",
                         groesse=len(inhalt), hochgeladen_am=date.today().isoformat())
        self.repo.save(skript)
        self.dateien.speichere(skript.id, inhalt)
        return skript

    def umbenennen(self, skript_id: str, dateiname: str) -> Skript:
        """Neuer Name. Die Endung bleibt: sie entscheidet, wie die Datei angezeigt und gelesen wird."""
        skript = self._skript(skript_id)
        name = _sauberer_name(dateiname)
        if not name:
            raise InvalidInput("Der Dateiname darf nicht leer sein.")
        skript.dateiname = _mit_endung(name, skript.dateiname)
        self.repo.save(skript)
        return skript

    def list_skripte(self, subject_id: str | None = None) -> list[Skript]:
        return sorted(self.repo.list(subject_id), key=lambda s: (s.hochgeladen_am, s.dateiname), reverse=True)

    def datei(self, skript_id: str, original: bool = False) -> tuple[Skript, bytes]:
        """Der Inhalt. Gibt es eine Fassung mit erkanntem Text, zeigt sie sich statt des Originals (sieht gleich aus,
        lässt sich aber markieren und kopieren); `original=True` liefert immer die hochgeladene Datei."""
        skript = self._skript(skript_id)
        if not original and self.dateien.vorhanden(_text_key(skript_id)):
            return skript, self.dateien.lies(_text_key(skript_id))
        inhalt = self.dateien.lies(skript_id)
        if inhalt is None:
            raise NotFound("Die Datei fehlt leider (nur die Angaben sind noch da).")
        return skript, inhalt

    def _lesefassung(self, skript_id: str) -> tuple[Skript, bytes]:
        """Was zum Auslesen dient: das Original. Nur wenn es keinen Text hat (gescannt), die Fassung mit erkanntem Text –
        ein Original mit echtem Text ist immer genauer als jede Texterkennung."""
        if self.leser is None:
            raise InvalidInput("Dateien lesen ist hier nicht eingerichtet.")
        skript, original = self.datei(skript_id, original=True)
        if skript.dateiname.lower().endswith(".pdf") and not self.leser.hat_text(skript.dateiname, original) \
                and self.dateien.vorhanden(_text_key(skript_id)):
            return skript, self.dateien.lies(_text_key(skript_id))
        return skript, original

    def ansichtstext(self, skript_id: str) -> str:
        """Reiner Text einer Datei zum Anzeigen (PowerPoint, OpenDocument) – ohne Layout."""
        skript, inhalt = self.datei(skript_id, original=True)
        if self.leser is None:
            raise InvalidInput("Dateien lesen ist hier nicht eingerichtet.")
        return self.leser.ansichtstext(skript.dateiname, inhalt)

    def bereich(self, skript_id: str, start: int, ende: int | None, original: bool = False) -> tuple[Skript, bytes, int, int, int]:
        """Ein Stück einer Datei (HTTP Range): (Skript, Bytes, start, ende, Gesamtgröße). Audio und Video werden so
        gespult, ohne dass jedes Mal die ganze Datei geladen wird; ein offenes Ende wird auf ein Stück begrenzt."""
        skript = self._skript(skript_id)
        schluessel = _text_key(skript_id) if not original and self.dateien.vorhanden(_text_key(skript_id)) else skript_id
        gesamt = self.dateien.groesse(schluessel)
        if gesamt is None:
            raise NotFound("Die Datei fehlt leider (nur die Angaben sind noch da).")
        if start >= gesamt or start < 0:
            raise InvalidInput("Dieser Abschnitt liegt hinter dem Ende der Datei.")
        ende = gesamt - 1 if ende is None else min(ende, gesamt - 1)
        ende = min(ende, start + BEREICH_MAX - 1)
        return skript, self.dateien.lies_bereich(schluessel, start, ende), start, ende, gesamt

    # Seitentexte (für Textqualität und Suche): einmal ausgelesen und neben der Datei gemerkt (`<id>.seiten`), solange sich
    # die Quelle (Textfassung oder Original) nicht ändert – ein 150-MB-Skript soll nicht bei jeder Suche neu gelesen werden
    def _seiten(self, skript_id: str) -> list[str]:
        skript = self._skript(skript_id)
        if self.leser is None:
            return []
        schluessel = _text_key(skript_id) if self.dateien.vorhanden(_text_key(skript_id)) else skript_id
        groesse = self.dateien.groesse(schluessel)
        if groesse is None:
            return []
        if self.dateien.vorhanden(_seiten_key(skript_id)):
            try:
                gemerkt = json.loads(self.dateien.lies(_seiten_key(skript_id)))
                if gemerkt.get("schluessel") == schluessel and gemerkt.get("groesse") == groesse:
                    return gemerkt["seiten"]
            except (ValueError, KeyError, TypeError):
                pass
        inhalt = self.dateien.lies(schluessel)
        if schluessel == skript_id and skript.dateiname.lower().endswith(".pdf") and not self.leser.hat_text(skript.dateiname, inhalt):
            seiten: list[str] = []                    # gescannt und noch nicht erkannt: es gibt nichts zu durchsuchen
        else:
            seiten = self.leser.seiten(skript.dateiname, inhalt)
        self.dateien.speichere(_seiten_key(skript_id), json.dumps(
            {"schluessel": schluessel, "groesse": groesse, "seiten": seiten}, ensure_ascii=False).encode("utf-8"))
        return seiten

    def qualitaet(self, skript_id: str) -> dict:
        """Geschätzte Zuverlässigkeit des erkannten Textes je Seite (0 bis 100) und die unsicheren Seiten."""
        seiten = self._seiten(skript_id)
        werte = [seitenqualitaet(t) for t in seiten]
        bekannt = [w for w in werte if w is not None]
        return {"seiten_gesamt": len(seiten),
                "durchschnitt": round(sum(bekannt) / len(bekannt)) if bekannt else None,
                "unsicher": [i + 1 for i, w in enumerate(werte) if w is not None and w < UNSICHER_UNTER],
                "schwelle": UNSICHER_UNTER}

    def suche(self, subject_id: str, anfrage: str, limit: int = 100) -> dict:
        """Volltextsuche in allen Skripten eines Fachs: alle Wörter müssen auf derselben Seite stehen."""
        woerter = suchwoerter(anfrage)
        if not woerter:
            raise InvalidInput("Bitte ein Suchwort eingeben.")
        treffer, ohne_text = [], []
        for skript in self.list_skripte(subject_id):
            seiten = self._seiten(skript.id)
            if not seiten and art(skript.dateiname) in ("pdf", "pages"):
                ohne_text.append(skript.dateiname)       # gescannt, Text noch nicht erkannt
            einzeln = len(seiten) == 1 and art(skript.dateiname) not in ("pdf", "pages")
            for nummer, text in enumerate(seiten, 1):
                fund = finde(text, woerter)
                if fund is not None:
                    treffer.append({"skript_id": skript.id, "dateiname": skript.dateiname, "art": art(skript.dateiname),
                                    "seite": None if einzeln else nummer, "ausschnitt": fund.ausschnitt,
                                    "von": fund.von, "bis": fund.bis})
                    if len(treffer) >= limit:
                        return {"treffer": treffer, "begrenzt": True, "ohne_text": ohne_text}
        return {"treffer": treffer, "begrenzt": False, "ohne_text": ohne_text}

    def fragen(self, skript_id: str) -> list[str]:
        """Die Fragen einer Fragenliste (PDF, Word, Pages) – nur ein Vorschlag, die Karteikarten legt der Nutzer an."""
        skript, inhalt = self._lesefassung(skript_id)
        return fragen_erkennen(self.leser.zeilen(skript.dateiname, inhalt))

    def karten(self, skript_id: str) -> dict:
        """Vorschläge für Karteikarten aus einer Datei. Ist sie ein Druckbogen der App („Als PDF drucken“), kommen die
        Antworten von der Rückseite mit; sonst wird sie als Fragenliste gelesen (Antworten leer)."""
        skript, inhalt = self._lesefassung(skript_id)
        paare = karten_aus_druckbogen(self.leser.textstuecke(skript.dateiname, inhalt))
        if paare:
            return {"quelle": "druckbogen", "karten": [{"frage": f, "antwort": a} for f, a in paare]}
        return {"quelle": "fragenliste", "karten": [{"frage": f, "antwort": ""} for f in self.fragen(skript_id)]}

    def vorschau_pdf(self, skript_id: str) -> bytes | None:
        skript, inhalt = self.datei(skript_id)
        return self.leser.pdf_vorschau(skript.dateiname, inhalt) if self.leser else None

    # Texterkennung für gescannte PDFs (ohne Text lässt sich nichts markieren oder kopieren)
    def text_status(self, skript_id: str) -> dict:
        """keine / laeuft / fertig / fehler; bei „fertig“ die Größe der Textfassung (kleiner als das Original dank Optimierung).
        Läuft eine Neuerkennung, bleibt die alte Fassung bis zum Ende erhalten und gilt weiter."""
        groesse = self.dateien.groesse(_text_key(skript_id))
        if skript_id in self._laufend:
            return {"status": "laeuft", "fehler": None, "groesse": groesse}
        if groesse is not None:      # eine fehlgeschlagene Neuerkennung lässt die bisherige Fassung gelten, meldet den Fehler aber mit
            return {"status": "fertig", "fehler": self._fehler.get(skript_id), "groesse": groesse}
        if skript_id in self._fehler:
            return {"status": "fehler", "fehler": self._fehler[skript_id], "groesse": None}
        return {"status": "keine", "fehler": None, "groesse": None}

    def text_erkennen_starten(self, skript_id: str, im_hintergrund: bool = True, neu: bool = False) -> None:
        """Startet die Erkennung (dauert bei einem ganzen Skript Minuten, darum eigener Thread, nicht abgewartet).
        `neu=True` erkennt noch einmal (z. B. nach besseren Einstellungen); die alte Textfassung bleibt, bis die neue fertig ist."""
        skript = self._skript(skript_id)
        if self.erkennung is None:
            raise InvalidInput("Texterkennung ist hier nicht eingerichtet.")
        if not skript.dateiname.lower().endswith(".pdf"):
            raise InvalidInput("Texterkennung gibt es nur für PDF-Dateien.")
        if skript_id in self._laufend:
            return
        if not neu and self.dateien.vorhanden(_text_key(skript_id)):
            return                                  # schon erkannt
        original = self.dateien.lies(skript_id)
        if original is not None and self.leser is not None and self.leser.hat_text(skript.dateiname, original):
            raise InvalidInput("Dieses PDF hat schon Text, die Erkennung ist nicht nötig.")
        self._fehler.pop(skript_id, None)
        self._laufend.add(skript_id)
        if im_hintergrund:
            threading.Thread(target=self._erkennen, args=(skript_id,), daemon=True).start()
        else:
            self._erkennen(skript_id)

    def _erkennen(self, skript_id: str) -> None:
        try:
            original = self.dateien.lies(skript_id)
            if original is None:
                raise InvalidInput("Die Datei fehlt leider.")
            self.dateien.speichere(_text_key(skript_id), self.erkennung.erkennen(original))
            self.dateien.loesche(_seiten_key(skript_id))       # die gemerkten Seitentexte gehören zur alten Fassung
        except Exception as e:
            logging.getLogger(__name__).exception("Texterkennung fehlgeschlagen")
            self._fehler[skript_id] = str(e) if isinstance(e, InvalidInput) else "Die Texterkennung ist fehlgeschlagen."
        finally:
            self._laufend.discard(skript_id)

    def delete(self, skript_id: str) -> None:
        self._skript(skript_id)
        self.repo.delete(skript_id)
        self.dateien.loesche(skript_id)
        self.dateien.loesche(_text_key(skript_id))
        self.dateien.loesche(_seiten_key(skript_id))

    # Fach-Hooks
    def discard_subject(self, subject_id: str) -> None:
        for skript in self.repo.delete_subject(subject_id):
            self.dateien.loesche(skript.id)
            self.dateien.loesche(_text_key(skript.id))
            self.dateien.loesche(_seiten_key(skript.id))

    def subject_status(self, subject_id: str) -> dict:
        return {"count": len(self.repo.list(subject_id))}
