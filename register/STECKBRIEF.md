# Register: Art, Steckbrief, Ortsbeschreibung und Übernahme ins Lexikon (Stand 2026-12-01)

## 1. Art eines Registers

Jedes Register hat jetzt eine `art`:

| art | Bedeutung | Besonderheit |
|---|---|---|
| `personen` | Personenregister, z. B. „Namen“ | Steckbrief je Eintrag, Gruppen |
| `orte` | Ortsregister | nur hier Koordinaten/Karte |
| `allgemein` | alles andere, z. B. „Völker“ | nur Name und Stellen |

**Migration** beim Start (`migrate_art`, gefahrlos mehrfach): Register ohne `art` bekommen sie aus dem Namen.
„Namen“, „Person…“ → `personen`; „Ort…“, „Städte“, „Länder“ → `orte`; sonst `allgemein`. Man kann die Art später in der Oberfläche ändern (`PUT /api/registers/{id}` mit `art`).

**Koordinaten:** `lat`/`lon` lassen sich nur noch bei Einträgen in Ortsregistern setzen (sonst Fehler 422). Vorhandene Koordinaten in anderen Registern bleiben gespeichert, werden aber nicht mehr angezeigt. Wird das Register wieder ein Ortsregister, sind sie wieder da. Beim Start schreibt der Dienst ins Log, wie viele solche Einträge es gibt. Stand 171 am 2026-12-01: keine.

## 2. Steckbrief (Personenregister) und Ortsbeschreibung (Ortsregister)

Beide nutzen dasselbe Modell. Felder und Gruppen haben ein Feld `bereich` (`personen` oder `orte`) und gelten nur in ihrem Bereich, also „alle Orte“ oder eine Ortsgruppe wie „Städte“. Die API nimmt `bereich` als Parameter, ohne Angabe gilt `personen`.

**Standardfelder der Ortsbeschreibung:** Beschreibung (langtext), Heutiger Name / Lage (text), Bedeutung (text), Ereignisse (ereignisse), Personen (person, mehrfach). Die Koordinaten bleiben am Eintrag (`lat`/`lon`).

**Anhänge** (Bilder, Karten, Fotos) gibt es noch nicht. Dafür bräuchte der Register-Dienst eine Dateiablage. Das ist ein möglicher nächster Schritt.

Getrennt in **Definitionen** (welche Felder gibt es) und **Werte** (was steht bei einer Person).

### Felddefinition (`steckbrief.json` → `felder`, je Fach)

| Feld | Typ | Bedeutung |
|---|---|---|
| `id` | str | |
| `subject_id` | str | Fach |
| `name` | str | Anzeigename, umbenennbar |
| `typ` | `text` `langtext` `zahl` `datum` `auswahl` `person` `ort` `bibelstelle` `beziehungen` `ereignisse` | nach dem Anlegen nicht mehr änderbar |
| `optionen` | list[str] | nur bei `auswahl` |
| `mehrfach` | bool | `auswahl`, `person`, `ort`, `bibelstelle`: mehrere Werte erlaubt |
| `geltung` | `alle` `gruppe` `person` | für wen das Feld gilt |
| `gruppe_id` | str | bei `geltung=gruppe` |
| `eintrag_id` | str | bei `geltung=person` |
| `position` | int | Reihenfolge |
| `ausgeblendet` | bool | ausgeblendet, Werte bleiben |
| `standard` | str | Schlüssel der Standardfelder, sonst leer |

**Standardfelder** (werden je Fach einmal angelegt, `geltung=alle`, wie eigene Felder umbenennbar, sortierbar, ausblendbar):
Bedeutung des Namens (text), Lebenszeit/Epoche (text), Herkunft (ort), Rolle/Amt (text), Wichtige Ereignisse (ereignisse), Notizen (langtext). Der Name selbst ist der Name des Register-Eintrags.

### Gruppe (`steckbrief.json` → `gruppen`, je Fach)
`id`, `subject_id`, `name` (eindeutig im Fach, z. B. „Könige“, „Propheten“, „Apostel“).

### Werte (am Register-Eintrag in `register.json`)
- `steckbrief`: `{feld_id: wert}`
  - text/langtext/datum: str, zahl: float, auswahl: str oder list[str]
  - person/ort: list[eintrag_id]
  - bibelstelle: list[str] (normalisiert, z. B. „1Mo 12,1-3“)
  - beziehungen: früherer Feldtyp (nur eine Richtung). Seit 2026-12-02 eigener Abschnitt mit Gegenrichtung, siehe `BEZIEHUNGEN.md`. Alte Werte werden beim Start umgewandelt, das Feld wird gelöscht, neue Felder dieses Typs gibt es nicht mehr.
  - ereignisse: list[{text, stellen}]
- `gruppen`: list[gruppe_id]

Ein Feld gilt für eine Person, wenn `geltung=alle` ist, ihre Gruppe passt oder es ihr eigenes Feld ist.

### Daten gehen nicht ohne Rückfrage verloren
- Person aus einer Gruppe nehmen oder `geltung` ändern: Die Werte bleiben gespeichert, die Oberfläche zeigt „n Werte ausgeblendet“. Gilt das Feld wieder, sind sie wieder da.
- Ausblenden löscht nichts.
- Ein Feld löschen, das noch Werte hat, geht nur mit `?bestaetigt=true`. Die Oberfläche fragt vorher mit der Zahl der Werte.
- Eine Gruppe mit eigenen Feldern lässt sich erst löschen, wenn diese Felder gelöscht oder umgestellt sind.
- Den Typ eines Feldes kann man nicht ändern (sonst würden Werte unlesbar).

### API (Register-Dienst, über den Kern `/api/register`)
- `GET /steckbrief/felder?subject_id=` (legt die Standardfelder beim ersten Aufruf an, mit `werte_anzahl` je Feld)
- `POST /steckbrief/felder`, `PUT /steckbrief/felder/{id}`, `DELETE /steckbrief/felder/{id}?bestaetigt=`
- `PUT /steckbrief/reihenfolge` `{subject_id, ids}`
- `GET/POST /steckbrief/gruppen`, `PUT/DELETE /steckbrief/gruppen/{id}`
- `GET /entries/{id}/steckbrief`, `PUT /entries/{id}/steckbrief` `{werte}`, `PUT /entries/{id}/gruppen` `{gruppen}`
- `POST /lexikon-vorschlaege` `{ids}`: Vorschlag für den Lexikon-Eintrag (Wort, Erklärung aus Steckbrief bzw. Koordinaten, Stellen)

## 3. Übernahme ins Lexikon

1. Im Personen- oder Ortsregister „Ins Lexikon“ tippen, Einträge abhaken (einzeln, mehrere oder „Alle“), dann „Übernehmen …“.
2. Der Register-Dienst baut je Eintrag einen Vorschlag. Stellen ohne Vers (nur Kapitel) kann das Lexikon nicht verknüpfen. Sie stehen dann in der Erklärung unter „Weitere Stellen“.
3. Der Lexikon-Dienst (`POST /api/glossar/eintraege/aehnlich`) sucht Duplikate:
   - `verknuepft`: Der Lexikon-Eintrag verweist schon auf diesen Register-Eintrag.
   - `gleich`: Der Name ist nach Normalisierung gleich (Groß/Klein, Ä=A=AE, ß=ss, ph=f, th=t, c=k, y=i, j=i, Doppelbuchstaben einfach).
   - `aehnlich`: Der Name ist sehr ähnlich (gleich bis auf ein stummes h wie Abram/Abraham, Ähnlichkeit ≥ 0,85 oder bis zu 2 Buchstaben länger, z. B. Elia/Elias, Mose/Moses).
4. Ohne Treffer wird der Eintrag neu angelegt. Bei Treffern zeigt die App beide Einträge nebeneinander, und man wählt: **zusammenführen** (je Feld: Lexikon, Register oder beides), **als neuen Eintrag anlegen** oder **überspringen**. „Übernehmen“ geht erst, wenn jeder Treffer entschieden ist.
5. Neue und zusammengeführte Lexikon-Einträge bekommen einen Register-Verweis zurück auf den Eintrag.
