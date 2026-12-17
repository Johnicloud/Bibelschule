"""Domäne: ein Glossar-Eintrag für ein griechisches Wort mit Erklärung und Bibelstellen.

Fachübergreifend (kein `subject_id`, siehe Arbeitspaket F) – anders als die Vorlage kennt dieser Dienst keine
Fächer. Jede Bibelstelle eines Eintrags legt beim Bibel-Dienst einen Verweis an (`art="glossar"`); `verweis_id`
hält die dortige ID fest, damit beim Ändern/Löschen des Eintrags der zugehörige Verweis wieder entfernt werden
kann. Fehlt `verweis_id` (z. B. weil der Bibel-Dienst beim Anlegen kurz nicht erreichbar war), bleibt die Stelle
trotzdem gültig – der Verweis-Eintrag beim Bibel-Dienst ist nur eine Randnotiz für „was verweist hierher?“,
nicht die Grundlage für die Chip-Anzeige selbst."""
from dataclasses import dataclass, field
from uuid import uuid4


def new_id() -> str:
    return uuid4().hex


@dataclass
class Stellenverweis:
    stelle: str              # kanonische Adresse, z. B. "Joh.3.16" (siehe glossar_app.domain.bible.Stelle.format())
    verweis_id: str | None = None


@dataclass
class RegisterVerweis:
    """Zeigt auf einen Eintrag im Register-Dienst eines Fachs (Namen/Orte/Völker …). Anders als ein
    Stellenverweis braucht das keinen Verweis beim Bibel-Dienst – das Register kennt selbst keine eingehenden
    Verweise, dieser Dienst merkt sich die drei IDs direkt (subject_id, register_id, eintrag_id) und löst den
    Anzeigenamen bei Bedarf über den Register-Dienst auf (siehe Oberfläche); ein gelöschter Register-Eintrag
    lässt den Verweis hier stehen (zeigt dann „nicht mehr gefunden“), er wird nicht automatisch aufgeräumt."""
    subject_id: str
    register_id: str
    eintrag_id: str
    id: str = field(default_factory=new_id)


@dataclass
class GlossarEintrag:
    wort: str                 # Begriff (griechisches Wort, Fachbegriff, eigenes Stichwort …)
    transliteration: str
    erklaerung: str
    stellen: list[Stellenverweis] = field(default_factory=list)
    register_verweise: list[RegisterVerweis] = field(default_factory=list)
    id: str = field(default_factory=new_id)
    kategorie: str = "begriff"   # Schlüssel aus glossar_app.domain.kategorien (person, ort, begriff oder eigene)

    @property
    def sort_key(self) -> str:
        return self.wort.casefold()
