# Register: Beziehungen zwischen Personen (Stand 2026-12-02)

Personen im Personenregister lassen sich verknüpfen, z. B. Ehepaare, Eltern und Kinder. Der Abschnitt „Beziehungen“ steht im Steckbrief.

## Modell (`data/register/beziehungen.json`, je Fach)

**Beziehungsart** (`arten`): `id`, `subject_id`, `name`, `rolle_a`, `rolle_b`, `gegenseitig`, `standard`, `position`.
Eine Rolle ist `{m, w, n, mehrzahl}`, z. B. Vater, Mutter, Elternteil, Eltern.

| standard | Seite a | Seite b | gegenseitig |
|---|---|---|---|
| `ehe` | Ehemann/Ehefrau | (gleich) | ja |
| `eltern` | Vater/Mutter | Sohn/Tochter | nein |
| `geschwister` | Bruder/Schwester | (gleich) | ja |
| `grosseltern` | Großvater/Großmutter | Enkel/Enkelin | nein |
| `lehrer` | Lehrer/Lehrerin | Schüler / Jünger | nein |
| `nachfolge` | Vorgänger | Nachfolger | nein |

Diese Arten werden beim ersten Aufruf je Fach angelegt. Eigene Arten haben eine Bezeichnung und eine Gegenrichtung, z. B. Onkel ↔ Neffe / Nichte, oder sie sind gegenseitig, z. B. Freund.

**Beziehung** (`beziehungen`): `id`, `subject_id`, `art_id`, `a_id`, `b_id`, `stellen` (normalisiert), `notiz`.
Sie wird **nur einmal** gespeichert. Beide Personen sehen sie, die Gegenrichtung ergibt sich aus der Art: Ehefrau Sara bei Abraham ist Ehemann Abraham bei Sara. Ändern und Löschen gelten damit immer für beide.

**Geschlecht** am Eintrag (`geschlecht`: `m`, `w` oder leer): Es wird nur für die Beschriftung gebraucht. Man setzt es im Abschnitt (Mann/Frau/offen), oder es ergibt sich aus der Wahl: „Ehefrau: Sara“ macht Sara zur Frau und bei der Ehe Abraham zum Mann. Bekannte Angaben werden nie überschrieben.

Regeln: Eine Person kann nicht mit sich selbst verknüpft werden. Dieselbe Art zwischen denselben zwei Personen gibt es nur einmal (Richtung egal). Beziehungen gibt es nur zwischen Einträgen aus Personenregistern desselben Fachs. Wird eine Person gelöscht, gehen ihre Beziehungen mit (die Oberfläche fragt vorher). Eine Art, die noch benutzt wird, lässt sich nur mit Bestätigung löschen.

**Neue Person:** Gibt es die Person noch nicht, wird sie im Register der Person angelegt, von der aus man einträgt, mit den Bibelstellen der Beziehung. Gibt es den Namen dort schon, wird dieser Eintrag genommen.

## API (Register-Dienst, über den Kern `/api/register`)
- `GET /beziehungsarten?subject_id=`, `POST /beziehungsarten` `{subject_id, rolle_a, rolle_b, gegenseitig, name?}`, `DELETE /beziehungsarten/{id}?bestaetigt=`
- `GET /entries/{id}/beziehungen`: `{person: {id, name, geschlecht}, beziehungen: [{id, art_id, art_name, standard, gegenseitig, seite, rolle, mehrzahl, rolle_mehrzahl, eigene_rolle, andere: {id, name, register_id, geschlecht}, stellen, notiz}]}`, aus Sicht dieser Person. `seite` ist die Seite der anderen Person.
- `POST /beziehungen` und `PUT /beziehungen/{id}` mit `{person_id, art_id, seite, geschlecht, andere_id | neue_person, stellen, notiz}`. `seite` und `geschlecht` gehören zur **anderen** Person (Tochter = Art eltern, Seite b, w).
- `DELETE /beziehungen/{id}`, `PUT /entries/{id}/geschlecht` `{geschlecht}`
- `GET /beziehungen?subject_id=`: je Person ein Text wie „Ehefrauen: Hagar, Sara; Söhne: Isaak, Ismael“ (für Export und Lexikon)
- `GET /entries` liefert je Eintrag `beziehungen_anzahl` und `geschlecht`. `GET /export?mit_beziehungen=true` hängt die Spalte „Beziehungen“ an.

Titel einer Gruppe: Bei einer Person steht ihre Bezeichnung („Ehefrau“). Heißen alle gleich, steht deren Mehrzahl („Söhne“). Bei gemischten Bezeichnungen steht die Mehrzahl der Art („Kinder“).

## Migration (beim Start, `migrate_feld`, gefahrlos mehrfach)
Werte des früheren Feldtyps `beziehungen` (`[{art, person_id, name}]`) werden echte Beziehungen. Bekannte Freitexte (Vater, Bruder, Ehefrau …) werden den Standardarten zugeordnet, unbekannte werden eigene Arten, freie Namen neue Personen. Danach wird das Feld samt Werten gelöscht. Das Log zeigt `Beziehungen aus altem Feld: {…}`.

## Oberfläche (`kern/frontend/src/components/register/`)
- `PersonenAuswahl.vue`: **gemeinsame** Personen- und Ortsauswahl (Suchfeld, Filter beim Tippen mit `app-kern` listenFilter, „neu anlegen“). Die Liste kommt nur aus `registerService.personenUndOrte()`. Genutzt in `BeziehungenAbschnitt` und `SteckbriefFeld` (Feldtypen person/ort).
- `BeziehungenAbschnitt.vue`: Abschnitt im Steckbrief, gruppiert nach Art. Namen springen zum Steckbrief der anderen Person (der Dialog merkt sich den Weg, „← Name“ führt zurück). Bibelstellen öffnen die Textbibel.
- `FamilienAnsicht.vue`: Großeltern, Eltern, Person ⚭ Ehepartner, Geschwister, Kinder, Enkel.
- Export im Register: optionales Feld „Beziehungen“ (Standard aus).
