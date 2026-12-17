"""Welche Dienste es gibt, wo ihr Code liegt und wo ihre Daten liegen.

Früher bekam jeder Dienst seinen eigenen Container, sein Datenordner war als /app/data eingehängt
(früher docker-compose.yml und docker-compose.override.yml). Im gemeinsamen Prozess (main.py) bekommt jeder Dienst
beim Laden genau diese Ordner über DATA_FILE bzw. DATA_DIR, sein Code bleibt unverändert.
"""
from dataclasses import dataclass, field
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[2]   # Repo-Wurzel (dort liegen kern/, register/, …)


@dataclass(frozen=True)
class Dienst:
    name: str                     # wie im Dienstverzeichnis des Kerns und in /api/<name>/…
    ordner: str                   # Ordner im Repo, der das Paket enthält
    datei: str | None = None      # Datenordner + Dateiname -> DATA_FILE (z. B. "register/register.json")
    ordner_daten: str | None = None   # Datenordner -> DATA_DIR (z. B. "bibel")
    braucht_bibel: bool = field(default=False)

    @property
    def paket(self) -> str:
        return self.name.replace("-", "_") + "_app"

    @property
    def pfad(self) -> Path:
        return WURZEL / self.ordner

    def umgebung(self, daten: Path, intern: str) -> dict[str, str]:
        """Umgebungsvariablen, die der Dienst beim Laden sieht (seine main.py liest sie einmal beim Import)."""
        env = {
            "KERN_URL": "",                          # keine Selbstanmeldung: der Kern kennt alle Dienste schon
            "SERVICE_URL": f"{intern}/{self.name}",
            "BIBEL_URL": f"{intern}/bibel",
        }
        if self.datei:
            env["DATA_FILE"] = str(daten / self.datei)
        if self.ordner_daten:
            env["DATA_DIR"] = str(daten / self.ordner_daten)
        return env


KERN = Dienst("kern", "kern/backend", datei="kern/subjects.json")

DIENSTE: list[Dienst] = [
    Dienst("karteikarten", "karteikarten", datei="decks.json"),   # liegt seit der alten App direkt in data/
    Dienst("lesenachweis", "lesenachweis", datei="lesenachweis/tasks.json"),
    Dienst("register", "register", datei="register/register.json"),
    Dienst("adressbuch", "adressbuch", datei="adressbuch/dozenten.json"),
    Dienst("bibelverse", "bibelverse", datei="bibelverse/verse.json"),
    Dienst("glossar", "glossar", datei="glossar/eintraege.json"),
    Dienst("notizen", "notizen", datei="notizen/kommentare.json"),
    Dienst("schnelllesen", "schnelllesen", datei="schnelllesen/einheiten.json"),
    Dienst("bibel", "bibel", ordner_daten="bibel"),
    Dienst("bibliothek", "bibliothek", ordner_daten="bibliothek"),
    Dienst("kommentare", "kommentare", ordner_daten="kommentare"),
    Dienst("pdfcreator", "pdfcreator", ordner_daten="pdfcreator"),
    Dienst("predigten", "predigten", ordner_daten="predigten"),
    Dienst("skripte", "skripte", ordner_daten="skripte"),
    Dienst("aufgabenleser", "aufgabenleser"),
    Dienst("fragenki", "fragenki"),
    # neuer-dienst.sh fügt hier ein
]


def auswahl(text: str | None) -> list[Dienst]:
    """DIENSTE=alle (Standard) oder eine Liste wie "karteikarten,register". "-fragenki" lässt einen weg."""
    text = (text or "").strip()
    if not text or text == "alle":
        return list(DIENSTE)
    teile = [t.strip() for t in text.split(",") if t.strip()]
    ohne = {t[1:] for t in teile if t.startswith("-")}
    mit = [t for t in teile if not t.startswith("-") and t != "alle"]
    basis = [d for d in DIENSTE if d.name in mit] if mit else list(DIENSTE)
    unbekannt = (set(mit) | ohne) - {d.name for d in DIENSTE}
    if unbekannt:
        raise ValueError(f"Unbekannte Dienste in DIENSTE: {', '.join(sorted(unbekannt))}")
    return [d for d in basis if d.name not in ohne]
