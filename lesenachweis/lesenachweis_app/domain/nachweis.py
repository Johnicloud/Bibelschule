"""Domäne: die Zeilen eines Pensums im Lesenachweis (PDF-Vorlage „Lesenachweis Pflichtlektüre“).

Seiten: Titel und gelesene Seiten wie bisher. Kapitel: zum Titel der gelesene Bereich und rechts „N Kapitel“,
z. B. „Apostelgeschichte 1–12“ / „12 Kapitel“ oder bei vier vollen Durchgängen „Apostelgeschichte 1–28 (4-mal)“ /
„112 Kapitel“. Kapitel werden von vorn gelesen gezählt (das Leseprotokoll kennt nur Mengen, keine Kapitelnummern)."""
from lesenachweis_app.domain.models import ReadingTask

BIS = "–"   # Halbgeviertstrich für Bereiche


def _bereich(bis: int) -> str:
    return "1" if bis == 1 else f"1{BIS}{bis}"


def kapitel_bereich(je_durchgang: list[int], umfang: int) -> str:
    """Gelesener Bereich aus den Kapitelzahlen je Durchgang. Volle Durchgänge werden zusammengefasst
    („1–28 (2-mal)“), angefangene einzeln angehängt („und 1–7“). Leer, wenn nichts gelesen ist."""
    gelesen = [min(n, umfang) for n in je_durchgang if n > 0]
    voll = sum(1 for n in gelesen if n >= umfang)
    teile = []
    if voll:
        teile.append(_bereich(umfang) + (f" ({voll}-mal)" if voll > 1 else ""))
    teile += [_bereich(n) for n in gelesen if n < umfang]
    return " und ".join(teile)


def _zeile(titel: str, unit: str, gelesen: int, je_durchgang: list[int], umfang: int) -> dict:
    if unit != "Kapitel":
        return {"titel": titel, "seiten": str(gelesen), "kapitel": None}
    bereich = kapitel_bereich(je_durchgang, umfang)
    return {"titel": f"{titel} {bereich}" if bereich else titel,
            "seiten": f"{gelesen} Kapitel", "kapitel": gelesen}


def nachweis_zeilen(task: ReadingTask) -> list[dict]:
    """Je Buch eine Zeile (bei Pensen aus mehreren Büchern), sonst eine Zeile für das Pensum.
    `kapitel` ist bei Kapitel-Pensen die Anzahl, sonst None (für eine Summenzeile im PDF)."""
    durchgaenge = range(1, task.passes + 1)
    if task.buecher:
        return [_zeile(b.title, task.unit, task.buch_done(b.id),
                       [sum(e.amount for e in task.entries if e.buch_id == b.id and e.durchlauf == n)
                        for n in durchgaenge], b.total)
                for b in task.buecher]
    return [_zeile(task.title, task.unit, task.done, [task.durchlauf_done(n) for n in durchgaenge], task.total)]
