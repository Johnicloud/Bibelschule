# Bibelschule: Projektnotizen

Diese Datei ist das Gedächtnis des Projekts. Wer an dem Code weiterarbeitet (Mensch oder Claude),
liest sie zuerst und aktualisiert sie nach jeder größeren Änderung.

## Ziel
Studienplaner für viele Fächer mit gleichem Aufbau (Aufgabenblatt, Lesenachweis, Karteikarten).
Obersoftware "Bibelschule" mit kleinen Services, die ihre Dienste an die große Software übergeben.
Sprache der Oberfläche und der Texte: Deutsch.

## Regeln
- Hexagonal: `domain` kennt nichts, `application` kennt nur Domäne und Ports, Adapter kennen die Anwendung.
- Jeder Dienst ist ein eigener Ordner mit eigenem Python-Paket (`<name>_app`), eigenen Daten und eigener API unter `/api`.
  Alle Dienste laufen zusammen in EINEM Prozess (`server/`, seit 2026-12-17): eingetragen in
  `server/server_app/dienste.py`, geladen erst beim ersten Aufruf. Der Kern spricht weiter per HTTP mit ihnen
  (intern `127.0.0.1:8171/<dienst>`), sein Port `ServiceGateway` ist unverändert.
- Schwere Bibliotheken (pymupdf, pypdf, reportlab) nur in der Funktion importieren, die sie braucht, nicht oben im
  Modul: sonst kosten sie Speicher, sobald der Dienst geladen ist, auch wenn nie eine PDF verarbeitet wird.
- Große Datenbestände (Bibeltext, Kommentare) nicht als Ganzes in den Speicher laden, sondern abfragen (SQLite).
- In `async def`-Routen nie blockierend arbeiten (Datei-I/O, HTTP zu einem anderen Dienst): `run_in_threadpool`.
  Im gemeinsamen Prozess hält das sonst die ganze App an, und ein Aufruf an einen anderen Dienst wartet auf sich selbst.
- Dienste teilen nur die Fach-ID, keine Datenbank.
- Ereignisse an andere Dienste laufen über den Port `EventPublisher`.
- Neue Funktion = zuerst Anwendungsfall und Test, dann Adapter, dann Oberfläche.
- Erweitern heißt: einen Dienst hinzufügen oder einen Dienst ändern, nie den Kern oder die Oberfläche anfassen müssen.
  Neue Dienste kommen aus `dienst-vorlage` (`./neuer-dienst.sh name "Anzeigename"`, trägt sie in
  `server/server_app/dienste.py` ein) und erscheinen über ihr Manifest (Reiter per `panel`, Kachel per `status`).
- Daten bleiben erhalten: neue Felder mit `.get(..., Standard)` lesen, alte Felder nie ohne Migration umbenennen oder
  löschen, Speichern nur über `storage.py` (atomar + tägliche Sicherung in `backups/`).
- Backend: Python + FastAPI. Frontend: Vue 3 + Tailwind (Hell/Dunkel), spricht nur mit dem Kern (`/api`). Start: `docker compose up --build` -> http://localhost:8170
  (ein Container). Ohne Docker: `cd server && DATEN=../data python -m server_app.main`. Betrieb: LXC, siehe `deploy/lxc/README.md`.

## Stand
- [fertig, 2026-12-17] **Schlank: ein Prozess statt 18 Container** (Wunsch Nutzer: „die App sehr schmal, Umbau auf 200 MB“).
  Vorher 1,3 GB in VM 171 (17 Python-Prozesse je ~37 MB Grundlast, Docker ~335 MB, VM-System ~250 MB), jetzt gemessen
  58 MB nach dem Start und 93 MB nach Abfragen in allen Bereichen (Bibelsuche über alles, Kommentare, Karten, Register).
  - `server/`: Starter (`server_app/main.py`), Dienstliste mit Datenpfaden (`dienste.py`), Lazy-Laden (`laden.py`:
    `/api/health` und gemerkte Manifeste in `data/server/manifeste.json` beantwortet der Platzhalter selbst, ohne den Dienst
    zu laden; ändert sich der Code eines Dienstes, gilt sein gemerktes Manifest nicht mehr), Oberfläche statt nginx
    (`statisch.py`: vorkomprimiert, Cache-Header wie vorher). Port 8170 nach außen, 8171 nur `127.0.0.1`.
  - Paket je Dienst umbenannt (`app` → `<name>_app`), sonst ließen sie sich nicht zusammen laden.
  - Kern: `KERN_START_ABGLEICH=aus` (im Starter gesetzt) lässt Abgleich und Statusabfrage beim Start weg; die Übersicht fragt
    nur Dienste mit `status`-Feldern im Manifest (die anderen lieferten ohnehin `{}`).
  - Bibel: `SqliteVersRepository` (`verse.db`, baut sich aus `verse.json`, das weiter mitgeschrieben wird), Port
    `BibeltextQuelle.suche_verse` (Suche in der Datenbank, Groß/Klein auch bei Umlauten). Kommentare:
    `SqliteEintraegeRepository` (`eintraege.db`, übernimmt `eintraege.json` einmal und benennt sie in `.vor-sqlite` um),
    Port `buecher_und_kapitel` fürs Inhaltsverzeichnis. Vorher las JEDE Kommentar-Abfrage die 32-MB-Datei (≈140 MB Spitze).
  - pymupdf/pypdf/reportlab nur noch in den Funktionen importiert (spart ≈40 MB, solange keine PDF verarbeitet wird).
  - `predigten` und `skripte`: Upload im Thread-Pool (blockierte sonst den Event-Loop, im gemeinsamen Prozess die ganze App).
  - `bibliothek`: Textebene erst nach `add_page` mischen (pypdf 7, wie im pdfcreator) – der Test schlug vorher fehl.
  - Ein `Dockerfile` und ein Dienst in `docker-compose.yml` für die Entwicklung, die Dockerfiles je Dienst,
    `docker-compose.override.yml`, das Frontend-nginx und `deploy/proxmox/` sind weg. Betrieb: `deploy/lxc/`
    (einrichten.sh, ausrollen.sh, systemd-Dienst).
- [fertig, 2026-11-16, noch nicht ausgerollt] Zwei-Faktor-Anmeldung (TOTP, RFC 6238) im Kern: `domain/totp.py` (Standardbibliothek),
  Konto-Felder `totp_geheimnis`/`totp_neu`/`totp_letzter_schritt`/`notfallcodes` (Hashes), `AuthService.zwei_faktor_*`,
  Login mit optionalem `code` (401 mit `zweiter_faktor: true`, wenn er fehlt/falsch ist), API `/api/me/zwei-faktor/{beginnen,
  bestaetigen,aus}`, Admin `/api/accounts/{u}/zwei-faktor-zuruecksetzen`. QR-Code als SVG über `segno` (neue Abhängigkeit,
  reines Python). Oberfläche: Code-Feld auf der Anmeldeseite, Abschnitt „Zwei-Faktor-Anmeldung“ auf der Konto-Seite
  (`components/ui/ZweiFaktorPanel.vue`), 8 Notfall-Codes einmal angezeigt. Tests `kern/backend/tests/test_zwei_faktor.py`.
- [fertig, 2026-11-16] Kopfleiste: nur noch drei Gruppen (Bibelschule, Schriften, Werkzeuge), Konto-Knopf mit Kürzel.
  Konkordanz ohne 200er-Grenze über die ganze Bibel, nach Buch gruppiert; Bibel-Regal verschwindet nach der Buchwahl.
- [fertig] Karteikarten-Dienst (Fächer, Karten: Umdrehen, Multiple Choice, Richtig/Falsch, Fälligkeit, Webhook, Fach-Hooks)
- [fertig] Kern: zentrale Fächerverwaltung, Dienstverzeichnis (`SERVICES`), Weiterleitung `/api/<dienst>/…`, Statusübersicht, Abgleich
- [fertig] Lesenachweis-Dienst mit Prognose (Seiten/Kapitel, Durchgänge, Frist, Tempo der letzten 14 Tage)
- [fertig] Register-Dienst: beliebig viele Register pro Fach (z. B. Namen, Orte, Völker), Einträge mit Bibelstellen, alphabetisch / Bibelreihenfolge / nach Stelle,
  Export CSV/Text je Register. Alte Namen/Orte wandern beim Start automatisch in die Register „Namen“ und „Orte“ (`migrate_legacy`).
  Oberfläche: alle Register als Reiter nebeneinander, Klick springt hin, Eintragsformular sofort darunter (Fokus bleibt im Namensfeld)
- [fertig] Lesestatus des Fachs (Kopf des Reiters Lesenachweis) und Gesamtfortschritt je Fach (Kopf der Fachseite und Startseite)
- [fertig] Plug-in-Mechanismus: Selbstanmeldung `POST /api/registry`, Manifest, Reiter/Kachel automatisch, `dienst-vorlage`, `neuer-dienst.sh`
- [fertig] Datensicherheit: atomares Schreiben, tägliche Sicherung, Übernahme vorhandener Karten als Fächer
- [fertig] Oberfläche: Start (Status je Fach), Fächer, Fach mit Reitern Aufgaben/Karteikarten/Lesenachweis/Register, Alle Karten, Lernen
- [fertig] Docker-Build, Oberfläche im Browser und die FastAPI-Schicht der Dienste geprüft (`docker compose up --build`, durchgeklickt).
- [fertig] Aufgaben als Umfang eines Fachs: Teil des Kerns (nicht eigener Dienst), Titel + optionale Frist + erledigt.
  Beim Fach-Anlegen gleich die ersten Aufgaben eintragbar, danach im Reiter „Aufgaben“ verwaltbar (hinzufügen, abhaken, löschen).
  Zählt wie ein Dienst zum Gesamtfortschritt (Anteil erledigter Aufgaben).
- [fertig] Frontend-Standard für neue Dienste: `/ui-kit.css` + `/ui-kit.js` (ausgeliefert vom Kern-Frontend unter `kern/frontend/public/`).
  `dienst-vorlage/app/adapters/inbound/ui.html` bindet beide mit absolutem Pfad ein (funktioniert auch im Reiter-iframe, da alles
  unter einem Origin läuft). So bringt jeder neue Dienst nur noch Inhalt mit, nicht eigenes CSS/JS für Knopf, Eingabefeld, Liste.
- [fertig] SE/Credits am Fach: `se` (Studieneinheiten, altes System) ist ein Feld am Fach im Kern; Credits = se * 1.5
  (neues System) wird live berechnet (`GET /api/subjects/{id}` liefert `se` und `credits`), nicht gespeichert.
  Eintragbar beim Fach-Anlegen und danach per Klick auf die SE-Anzeige im Fach-Kopf.
- [fertig] Adressbuch-Dienst: Dozenten (Name, E-Mail, Telefon, Notiz), beliebig vielen Fächern zuordenbar (eigene
  Zuordnungsliste je Dozent, nicht über die Fach-ID hinaus geteilt). Löscht der Kern ein Fach, verschwindet nur die
  Zuordnung, der Dozent bleibt. „Mail vorbereiten“ öffnet einen mailto-Link (Betreff = Fachname, geholt per
  Browser-Fetch direkt vom Kern) – nichts wird automatisch verschickt.
- [fertig] Skripte-Dienst: Dateien (PDF u. a.) je Fach hochladen (multipart, max. 200 MB), Angaben in `skripte.json`,
  Inhalt in `data/skripte/dateien/<id>` (beides über `storage.py`, der Inhalt ohne tägliche Sicherung). Direkt im
  Reiter lesbar (Inline-iframe-Vorschau über `/datei`, `Content-Disposition: inline`) und herunterladbar.
- [fertig] Bibelverse-Dienst: Verse mit Bibelstelle + Text, `subject_id = null` heißt „allgemein“ (kein Fach).
  Gleiches Leitner-System wie Karteikarten (Stufen/Logik 1:1 übernommen). Lernen im Fach-Reiter zeigt die fälligen
  Verse des Fachs UND die allgemeinen zusammen. Zwei Lernmodi: Aufdecken (wie Karteikarten) und „Anfangsbuchstaben“
  (nur Anfangsbuchstaben jedes Wortes eintippen, sofortiger Abgleich rein im Browser, kein Server-Aufruf nötig).
- [fertig] Adresse-Feld für Dozenten (Adressbuch), nützlich für die Brief-Option im echten Aufgabenblatt.
- [fertig] Dozenten direkt beim Fach-Anlegen auswählbar: die Oberfläche lädt die Dozentenliste vom Adressbuch-Dienst
  und ordnet die gewählten nach dem Anlegen zu (`POST /api/adressbuch/dozenten/{id}/faecher/{subjectId}`). Reine
  Frontend-Orchestrierung über die bestehende `/api/<dienst>/…`-Weiterleitung, der Kern weiß nichts von Dozenten.
- [fertig] Credits direkt am Fach eingebbar: zweites Eingabefeld neben SE im Anlege-Formular, beide halten sich im
  Formular gegenseitig synchron (Credits = SE × 1,5); gespeichert wird weiterhin nur `se` im Kern (eine Quelle der Wahrheit).
- [fertig] Starttermin beim Lesepensum: `start`-Feld (optional). Daraus berechnet die Prognose `plan_per_day`
  (Umfang gleichmäßig von Start bis Frist verteilt) – zusätzlich zu `needed_per_day` (Rest ab heute) und
  `pace_per_day` (bisheriges Tempo). Zeigt von Tag eins an ein sinnvolles Tagesziel, auch bevor gelesen wurde.
- [fertig] Tagesziel-Hinweis im Lesenachweis: Banner „Heute noch nicht gelesen – Ziel: X“ (aus `needed_per_day`,
  sonst `plan_per_day`), solange heute noch kein Eintrag für das Pensum da ist. Reine Anzeige, kein neuer Datensatz.
- [fertig] Lesepensum aus mehreren Büchern: optionale `buecher`-Liste (Titel + eigener Umfang je Buch), `total`
  wird dann automatisch als Summe gesetzt (wie „Pflicht-Lektüre 600 Seiten“ aus mehreren Titeln im Aufgabenblatt).
  Ohne Bücherliste bleibt der einfache einzelne Umfang wie bisher.
- [fertig] Login: Konten per Skript (`./neues-konto.sh "Name" "Passwort"`) oder, einmal angemeldet, über die
  Oberfläche (Profilseite „Konto“, Klick auf den eigenen Namen) – keine Selbstregistrierung ohne Anmeldung.
  Alle Konten sehen dieselben Fächer (gemeinsames Lernen) – das Konto regelt nur den Zugang, keine Datentrennung,
  kein Dienst musste dafür geändert werden. Sitzung über httpOnly-Cookie, Passwort als PBKDF2-Hash (stdlib,
  keine neue Abhängigkeit). Der Kern prüft bei jedem `/api/…`-Aufruf außer `/api/health`, `/api/registry`
  (Selbstanmeldung der Dienste, interner Docker-Verkehr) und `/api/login`; schützt damit automatisch auch jeden
  weitergereichten Dienst, da die Oberfläche nur über den Kern spricht. Sitzungen liegen nur im Speicher
  (Neustart des Kerns meldet alle ab) – bewusst so, keine Sitzungsdatei, die man stehlen könnte.
  Eigenes Passwort ändern: `PUT /api/me/password` (altes + neues Passwort), Profilseite.
- [fertig] Fach bearbeiten (nicht nur bei der Anlage): auf der Fachseite „Bearbeiten“ öffnet ein Formular mit
  Name, SE/Credits (synchron wie beim Anlegen) und Dozenten (Mehrfachauswahl, gleicht beim Speichern per
  Zuordnen/Entfernen mit dem Adressbuch ab). Ersetzt die alten einzelnen `prompt()`-Dialoge für Umbenennen/SE.
  Dozentenauswahl steht jetzt auch beim Anlegen direkt neben SE/Credits, nicht mehr darunter.
- [fertig] Admin-Konten: `is_admin`-Feld am Konto. Nur Admins dürfen `/api/accounts` (Liste, Anlegen) nutzen,
  sonst 403. `./neues-konto.sh` legt immer Admins an (wer Shell-Zugriff auf den Container hat, hat ohnehin
  vollen Zugriff); weitere, auch nicht-Admin-Konten legt ein Admin über die Oberfläche an. Bestehendes
  erstes Konto wurde einmalig von Hand in `accounts.json` auf `is_admin: true` gesetzt (keine Migration nötig,
  neue Konten tragen das Feld von Anfang an; alte ohne das Feld gelten als `false`, siehe `.get(..., False)`).
- [fertig] Automatische Abmeldung nach Inaktivität (wie bei einer Finanz-App), zweistufig:
  Server (`MemorySessionStore`, `IDLE_TIMEOUT = 15 min`): jede Sitzung hat ein gleitendes Zeitfenster – jeder
  erfolgreiche Aufruf schiebt die Frist weiter, ohne Aufruf länger als 15 Minuten gilt sie als abgelaufen.
  Frontend (`App.vue`): eigener 15-Minuten-Inaktivitätstimer (Maus/Tastatur/Touch/Scroll setzt ihn zurück)
  meldet zusätzlich sofort lokal ab, ohne auf einen fehlgeschlagenen Serveraufruf warten zu müssen.
- [fertig] Oberfläche im Finanzapp-Stil: ein rundes Benutzer-Symbol (Personen-Silhouette, `AccountMenu.vue`)
  oben rechts bündelt Hell/Dunkel, „Konto“ (Profilseite) und „Abmelden“ statt einzelner Knöpfe nebeneinander.
  Navigation: „Start“ ist kein eigener Reiter mehr (nur noch per Logo-Klick erreichbar), „Adressbuch“ ist jetzt
  ein globaler Reiter (`AdressbuchView.vue`: alle Dozenten anlegen/löschen, unabhängig vom Fach; Zuordnung zu
  einem Fach bleibt Sache des jeweiligen Fachs). Passwort-Formulare verlangen das neue Passwort zweimal.

- [fertig] PDF-Vorlagen-Dienst (`pdfcreator`): füllt PDF-Formulare serverseitig aus (reportlab-Overlay + pypdf-Merge,
  keine KI nötig für das Ausfüllen selbst). Mitgeliefert: „Lesenachweis Pflichtlektüre“ (BEE-Formular) mit von Hand
  vermessenen Feldpositionen (`domain/standard_vorlage.py`), Platz für 6 Bücher (Titel+Seiten je Zeile).
  Fachübergreifend (kein `panel`, keine Fach-Daten) – trotzdem mit den drei Pflicht-Endpunkten des Fach-Vertrags,
  damit der Kern beim Abgleich keine Ausnahme braucht.
  Neue Vorlage hochladen (`POST /api/vorlagen`, multipart): bekommt noch keine Feldpositionen (die trägt man von
  Hand in `vorlagen.json` ein), aber einen KI-Vorschlag von Ollama, welche Angaben im Formular vorkommen – reiner
  Lesetext zur Orientierung, keine automatische Positionierung (siehe Entscheidungen: Ergebnisse der KI sind
  Vorschläge). Ollama läuft nicht in diesem Compose-Stack, sondern lokal auf dem Mac; Adresse über `OLLAMA_URL`
  (Default `http://host.docker.internal:11434`, siehe `.env.example`), 180 Sekunden Zeitlimit (lokale Modelle
  brauchen länger als eine Cloud-API). Ohne `OLLAMA_URL` oder bei Netzwerkfehler gibt es einfach keinen Vorschlag
  (`NullTextKI` bzw. abgefangener Fehler), der Upload selbst schlägt nie deswegen fehl.

- [fertig] Bibelverse ausgearbeitet: Vers bearbeiten (`PUT /api/verse/{id}`, ändert Bibelstelle/Text/Zuordnung
  Fach↔allgemein, lässt Lernstufe und Fälligkeit unangetastet – Bearbeiten ist kein Lernerfolg). Oberfläche zeigt
  jetzt je Vers die Leitner-Stufe („neu“, „Stufe n (x Tage)“, „sicher gelernt“ ab Stufe 4) und das Fälligkeitsdatum,
  dazu oben im Fach-Reiter einen Fortschritts-Satz „X von Y Versen dieses Fachs sicher gelernt“.

- [fertig] Oberfläche im Design der Finanzapp (`/Users/admin/finanzapp`, Vorbild begutachtet: `main.css`,
  `knoepfe.css`, `seiten.css`, `AppRoot.vue`/`HaushaltsbuchNavigation.vue`): Farben als CSS-Variablen
  (`--color-primary`, `-primary-darker`, `-theme`, `-theme-inv`, `-backdrop`, `-highlight`, `-link`, `-error`,
  `-success`) in `style.css`, per `.dark`-Klasse umgeschaltet (nicht `prefers-color-scheme`) – `useTheme.js`
  schaltet weiter nur die Klasse, der Rest folgt automatisch. `tailwind.config.js` bindet sie als Farben ein
  (`bg-primary`, `text-theme-inv`, …), nur Bibelschule bleibt beim Teal-Markenton statt dem Blau der Finanzapp.
  `.panel`/`.btn`/`.input` in `style.css` sind jetzt zentral über diese Tokens definiert (wie `seiten-karte`/
  `schaltflaeche` dort): Knöpfe heben beim Hover leicht ab (`hover:-translate-y-0.5`) statt nur die Farbe zu
  wechseln, Primär-Knopf mit farbigem Schatten. `AppHeader.vue`: Kopfleiste in Primärfarbe (wie `.app-header`
  dort) statt neutralem Grau, Navigation als Pillen-Leiste (aktiver Reiter = weiße Pille), „Start“-Logo links.
  `AccountMenu.vue` entsprechend angepasst (weißes Icon auf der farbigen Leiste). Nur die gemeinsamen
  Bausteine wurden umgestellt, nicht jede Seite einzeln nachgezogen – Status-Badges u. Ä. mit eigenen Farben
  (rose/amber/violet) blieben unverändert, das UI-Kit der Plugin-Dienste (`/ui-kit.css`) ebenfalls (eigenes,
  bewusst minimales System, siehe oben). Tailwind v3 (nicht v4 wie bei der Finanzapp): keine `@theme`-Direktive,
  Variablen normal in `:root`/`.dark` definiert und über `theme.extend.colors` eingebunden; Opacity-Modifier auf
  diesen Custom-Properties (`text-theme-inv/70`) schlagen in v3 fehl, stattdessen eine `opacity-*`-Utility nehmen.

- [fertig] Fach-Status (5 Stufen): `angelegt` · `begonnen` · `in_arbeit` · `klausur_offen` („Nur Klausur fehlt“) ·
  `abgeschlossen`. Automatisch aus dem Gesamtfortschritt hergeleitet (`SubjectService._fach_status`, Kern),
  keine eigene Pflege nötig. Sonderfall: ist nur noch eine Aufgabe offen, deren Titel „Klausur“ enthält, zeigt
  das Fach `klausur_offen` statt der reinen Prozent-Stufe. Der Schlüssel kommt als `stufe` in `/overview` und
  `/subjects/{id}/overview` mit; Anzeige/Label/Farbe stehen im Frontend (`domain/status.js`, `FACH_STATUS`),
  wie beim Lesestatus des Lesenachweis-Dienstes.
- [fertig] Dienst `aufgabenleser`: liest ein hochgeladenes Aufgabenblatt (PDF, `POST /api/lesen`) und lässt
  Ollama daraus eine Liste von Aufgaben vorschlagen (`titel`, `frist`, `gewichtung`) – reiner Lesetext-zu-JSON-
  Vorschlag, legt nie selbst etwas an (siehe Entscheidungen: Ergebnisse der KI sind immer nur Vorschläge).
  Fachübergreifend wie `pdfcreator` (kein `panel`, keine eigenen Fach-Daten, nur die drei Pflicht-Endpunkte).
  PDF-Text über `pypdf` (wie bei `pdfcreator`), gleicher `OLLAMA_URL`/`OLLAMA_MODEL`-Mechanismus. Ohne
  `OLLAMA_URL` liefert `/api/lesen` 422 (anders als bei `pdfcreator`: hier ist die KI der ganze Zweck des
  Diensts, kein optionaler Zusatz). Oberfläche: im Fach-Reiter „Aufgaben“ lädt man die PDF hoch, bekommt eine
  Liste mit Kontrollkästchen (alle vorausgewählt), wählt ab/zu und legt die ausgewählten per Klick als echte
  Aufgaben über die bestehende Aufgaben-API des Kerns an; die rohe KI-Antwort bleibt in einem Klapptext
  sichtbar, auch wenn sich daraus kein gültiges JSON gewinnen ließ. `pdfcreator` bleibt für den umgekehrten Weg
  (Vorlage ausfüllen/exportieren) zuständig – zwei getrennte Dienste für Lesen und Schreiben von PDFs.

- [fertig] Oberfläche weiter an die Finanzapp angeglichen und mit durchgängigen Symbolen versehen:
  - Aktiver Reiter hatte bisher einen weißen Hintergrund auf der farbigen Kopfleiste (kaum lesbar). Die Reiter
    stehen jetzt in `AppNav.vue`, einer eigenen Pillen-Leiste unterhalb der Kopfleiste (wie Übersicht/Planung bei
    der Finanzapp auf dem Desktop), aktiver Reiter mit `bg-primary text-white`. `AppHeader.vue` zeigt nur noch
    Logo und Benutzer-Symbol.
  - Alle Symbole zentral in `components/ui/AppIcon.vue` (ein `name`, ein Satz Strichpfade) statt verstreuter
    Inline-SVGs – neue Symbole kommen nur noch dort hinzu.
  - Hell/Dunkel als Kippschalter (`ThemeSwitch.vue`, Sonne/Mond im Knopf) im Benutzermenü statt Textzeile, wie
    `ThemeToggle.vue` der Finanzapp.
  - „Lernen“ ist kein eigener Reiter mehr, sondern ein Schnellzugriff unten rechts (`StudyFab.vue`, rund, fest),
    wie die Schnellerfassung der Finanzapp.
  - Dienste-Übersicht (online/offline, „Dienste abgleichen“) zog von der Startseite in die Konto-Seite
    (`ProfileView.vue`, Abschnitt „Dienste“) – dort, wo auch die Benutzerverwaltung ist.
  - Fach-Kacheln auf der Startseite zeigen nur noch Name, Status-Badge (siehe unten) und Gesamtfortschritt;
    das Aufschlüsseln nach Dienst gehört in die Reiter der Fach-Seite (dafür sind sie da), nicht in die Kachel.
    Eine „+ Neues Fach“-Kachel öffnet das Anlage-Formular inline, genau wie „Neuen Benutzer anlegen“ auf der
    Konto-Seite ein Formular öffnet – das Formular selbst (`SubjectCreateForm.vue`) ist jetzt eine gemeinsame
    Komponente für Startseite und Fächer-Seite, keine doppelte Logik mehr.
  - Fach umbenennen/bearbeiten hat jetzt ein Stift-Symbol statt eines Text-Knopfes (Fächer-Liste und Fach-Kopf).
  - Dozenten-Auswahl (beim Fach anlegen und beim Fach bearbeiten) ist ein Dropdown (`DozentenAuswahl.vue`,
    Knopf mit Auswahl-Text, Häkchen-Liste darunter) statt einer offenen Checkbox-Reihe.
  - Reiter innerhalb eines Fachs (`SubjectView.vue`) zeigen jetzt auch Symbole, aktive Markierung über
    `border-primary text-primary` (Token-Farbe) statt hartem `teal-600`.

- [fertig] Lesenachweis weiter ausgearbeitet: Leseeintrag ohne Notiz-Feld (Angabe war unnötig, Backend-Feld
  `note` bleibt für alte Daten erhalten, wird nur nicht mehr befüllt). „Neues Lesepensum“ steht jetzt hinter
  einem Knopf („+ Neues Pensum“) statt dauerhaft offen zu sein. Pensum bearbeiten (`PUT /api/lesenachweis/
  tasks/{id}`, `ReadingService.update_task`): Stift-Symbol wie beim Fach öffnet ein Formular mit denselben
  Feldern wie beim Anlegen (Titel, Umfang/Einheit oder Bücherliste, Durchgänge, Start, Frist); Leseprotokoll
  bleibt beim Bearbeiten unangetastet.

- [fertig] Anfangsbuchstaben-Modus bei Bibelverse: Prüfung läuft jetzt bei jedem Tastendruck (kein „Prüfen“-Knopf
  mehr). Erster falscher Buchstabe -> sofort als falsch bewertet (`POST .../review {correct:false}`, einmalig),
  Verstext zur Kontrolle gezeigt, Eingabe geleert zum Wiederholen; erst wenn der Vers danach richtig getippt
  wird, geht es automatisch zum nächsten fälligen Vers weiter (ohne erneute Bewertung). Vollständig richtig beim
  ersten Versuch -> sofort als richtig bewertet, kurze Bestätigung, automatisch weiter. Vorher musste man extra
  auf „Prüfen“ und danach auf „Weiter“ klicken.

- [fertig] Lesenachweis weiter ausgearbeitet:
  - Pensen-Kacheln im Fach-Reiter jetzt wie die Fächer-Kacheln der Startseite angeordnet: zweispaltiges Grid,
    „+ Neues Pensum“ als eigene Kachel am Ende, Anlege-/Export-Formular als Panel oberhalb statt dauerhaft offen.
  - Buchbezogene Seiten: bei Pensen aus mehreren Büchern lässt sich jeder Leseeintrag einem Buch zuordnen
    (`buch_id` an `ReadingEntry`, `ReadingTask.buch_done()`). Eintragsformular zeigt dann eine Buchauswahl,
    die Büchliste je Pensum zeigt „gelesen/gesamt“ pro Buch.
  - PDF-Export über den bestehenden `pdfcreator`-Dienst (Vorlage „Lesenachweis Pflichtlektüre“): Knopf „Als PDF
    exportieren“ sowohl je einzelnem Pensum (dessen eigene Bücher) als auch für das ganze Fach (alle Bücher aller
    Pensen zusammen, max. 6 Zeilen wie die Vorlage). Fragt nur Name/Gemeinde ab, Fach kommt vom Fach selbst. Reine
    Frontend-Orchestrierung (`pdfcreatorService.js` ruft `/api/pdfcreator/vorlagen/{id}/fuellen` auf, liefert ein
    PDF-Blob statt JSON – eigener Adapter ohne den gemeinsamen `createCall`, siehe `adapters/http.js`).

- [fertig] Ollama-Aufgabenvorschläge erkennen Lesepensen: ein Vorschlag mit Mengenangabe im Titel (z. B.
  „Pflicht-Lektüre 600 Seiten“, Muster `/(\d+)\s*(seiten|kapitel)/i`) wird im Aufgaben-Reiter als eigene Gruppe
  „Lesepensen“ angezeigt (von den echten „Aufgaben“ getrennt) und beim Übernehmen automatisch als Lesenachweis-
  Pensum angelegt (`reading.add(...)`) statt als Aufgabe. Reine Heuristik im Frontend (`AufgabenPanel.vue`) – der
  `aufgabenleser`-Dienst selbst kennt den Lesenachweis nicht und bleibt bei reinen Titel/Frist/Gewichtung-Vorschlägen.

- [fertig] Register-Export reparierte: Die Knöpfe „Export CSV“/„Export Text“ im Register-Reiter waren schon da,
  liefen aber als einfache `<a href download>`-Links – bei abgelaufener Sitzung lud der Browser dadurch die
  JSON-Fehlermeldung (`{"detail":"Bitte anmelden."}`) als vermeintliche CSV-Datei herunter, ohne dass das auffiel.
  Jetzt wie der PDF-Export über `pdfcreator` (Vorbild `pdfcreatorService.js`): `registerApi.exportieren()` holt die
  Datei per `fetch` als Blob, bei 401 greift dieselbe Weiche wie bei jedem anderen Aufruf (`loggedIn.value = false`,
  zurück zur Anmeldeseite) statt einer kaputten Datei; echte Fehler zeigt eine Zeile unter den Export-Knöpfen.

- [fertig] Eigenes Profil: `Account` (Kern) hat jetzt `vorname`/`nachname`/`gemeinde` (optional, `None`-Default,
  wie bei `is_admin` ohne Migration – alte Konten lesen einfach `None`). `PUT /api/me` (`AuthService.update_profile`)
  speichert sie, `GET /api/me` und `POST /api/login` liefern sie mit. Konto-Seite hat dafür einen neuen Abschnitt
  „Profil“ oberhalb von „Passwort ändern“. Zweck: der Lesenachweis-PDF-Export (`ReadingPanel.vue`/`TaskCard.vue`)
  füllt Name und Gemeinde jetzt aus diesen Profilwerten vor (`state/auth.js`: `vorname`/`nachname`/`gemeinde`,
  gesetzt beim Login und bei `/me`), bleibt aber ein normales, überschreibbares Eingabefeld – kein Pflichtfeld,
  kein Zwang zum Pflegen des Profils. Nebenbei behoben: `authService.createAccount(...)` nahm das dritte Argument
  (`is_admin`) entgegen, reichte es aber nie an die API weiter – das Admin-Kästchen beim Benutzer-Anlegen wirkte
  dadurch nie.
- [fertig] Lesenachweis-PDF-Export füllt jetzt die TATSÄCHLICH gelesene Menge je Buch/Pensum (`b.done` bzw.
  `forecast.done`, aus dem bereits vorhandenen `buch_done()`/`Forecast.done` der Lesenachweis-Domäne), nicht mehr
  den geplanten/maximalen Umfang (`b.total`/`t.total`). Reiner Frontend-Fix (`ReadingPanel.vue`, `TaskCard.vue`),
  die Backend-Daten dafür gab es schon.

- [fertig] Adressbuch: Adresse jetzt in getrennten Feldern statt einer Freitextzeile – `strasse`/`plz`/`ort` am
  `Dozent` (Kern-Regel „alte Felder nie ohne Migration umbenennen/löschen“: das alte `adresse`-Feld bleibt für
  bestehende Daten erhalten, neue Dozenten füllen nur noch die drei neuen Felder). Anzeige bevorzugt die neuen
  Felder, fällt für ältere Dozenten auf `adresse` zurück (`anschrift()` in `AdressbuchView.vue`).
  Dozent-anlegen-Formular ist jetzt wie bei Fächern/Pensen hinter einem Knopf („+ Neuer Dozent“), dazu eine
  „+“-Kachel am Ende der Liste.
- [fertig] „Neuer Eintrag“-Formulare vereinheitlicht: Aufgaben (`AufgabenPanel.vue`) und Karteikarten
  (`DeckPanel.vue`) öffnen ihr Anlege-Formular jetzt ebenfalls über einen Knopf („+ Neue Aufgabe“/„+ Neue Karte“)
  statt es dauerhaft zu zeigen, wie bei Fächern/Pensen/Dozenten. Ausnahme bewusst: das Eintragsformular im
  Register (`RegisterPanel.vue`) bleibt dauerhaft offen – dort ist das Absicht (siehe Register-Eintrag oben,
  „Fokus bleibt im Namensfeld“), ein Knopf würde das schnelle Nacheinander-Eintragen nur erschweren.

- [fertig] Neue Symbole für Adressbuch (schon vorhanden, nur noch nicht verdrahtet), Bibelverse (Lesezeichen)
  und Skripte (Dokument) in `AppIcon.vue`. Navigation jetzt überall reine Symbole ohne Text, Name per
  `title`/`aria-label` (Tooltip beim Hovern, weiterhin per Tastatur/Screenreader erreichbar): die globale
  Pillen-Leiste (`AppNav.vue`) und die Reiter innerhalb eines Fachs (`SubjectView.vue`, `TAB_ICONS` um
  `adressbuch`/`bibelverse`/`skripte` ergänzt, vorher fielen die drei auf das Baustein-Symbol zurück).

- [fertig] Fach-Kopf aufgeräumt: `ProgressPanel.vue` zeigt nur noch die Gesamtfortschritt-Zahl mit Balken,
  nicht mehr dauerhaft die Aufschlüsselung je Dienst darunter (war zu viel auf einmal direkt unter dem Titel).
  Die Aufschlüsselung gibt es jetzt als eigener, erster Reiter „Übersicht“ (`SubjectOverview.vue`, Raster-Symbol):
  je Dienst eine klickbare Kachel mit Fortschritt/Kurztext, ein Klick springt in den jeweiligen Reiter
  (`@go` → `update:tab`). Alle Stellen, die ein Fach öffnen, springen jetzt auf `uebersicht` statt `aufgaben`
  (`App.vue`, `HomeView.vue`, `SubjectsView.vue` über `App.vue`). `TAB_ICONS` zog dafür von `SubjectView.vue`
  nach `domain/status.js` (eine Stelle für beide Komponenten, die Reiter-Symbole brauchen).

- [fertig] Lesenachweis-Pensum-Kachel (`TaskCard.vue`) minimalisiert: auf einen Blick nur noch Titel, Status-
  Badge, Frist und – falls heute noch nichts gelesen – das Tagesziel als eine Zahl, dazu ein schlichter
  Fortschrittsbalken ohne Text. Der ausführliche Prognose-Satz („Zurzeit X Seiten pro Tag, nötig sind Y …“) und
  die Start/Plan-Angaben in der Kopfzeile fielen weg. Bücher-Aufschlüsselung, Eintragen-Formular, Leseprotokoll
  und die Knöpfe (PDF-Export/Löschen) blieben wie gewohnt sichtbar, auf expliziten Wunsch so entschieden
  (Auswahl per Nachfrage, nicht geraten).
- [fertig] Fach-Kopf weiter überarbeitet: Name, Status-Badge, SE/Credits und Gesamtfortschritt (samt Balken)
  stehen jetzt in einer gemeinsamen Kachel (`ProgressPanel.vue` hat keinen eigenen Kachel-Rahmen mehr, lebt in
  der Kachel von `SubjectView.vue`). „Zurück zu den Fächern“ ist kein Text-Knopf mehr auf der Seite, sondern ein
  Pfeil-Symbol neben dem „Bibelschule“-Logo in der Kopfleiste (`AppHeader.vue`, neue Props `zurueck`/`@back`,
  nur sichtbar während man in einem Fach ist). Die Reiter-Leiste darunter ist jetzt so breit wie die Kachel
  darüber (Pillen-Leiste wie `AppNav.vue`, Reiter teilen sich die Breite gleichmäßig auf, `flex-1`) statt eines
  schmalen Unterstrich-Streifens, Symbole entsprechend größer (`h-6 w-6` statt `h-5 w-5`).

- [fertig] Optionale Dienste und Übersicht aus Aufgaben: `Subject.aktive_dienste` (Kern) listet, welche der
  optionalen Dienste (Register/Karteikarten/Bibelverse/Skripte, siehe `OPTIONAL_SERVICES` in `domain/status.js`)
  für ein Fach eingeblendet sind – ohne Eintrag dort gibt es weder einen Reiter noch eine Kachel dafür. Aufgaben
  und Lesenachweis sind fest, immer da. `PUT /api/subjects/{id}/dienste` setzt die Liste; die Übersicht
  (`SubjectOverview.vue`) zeigt für inaktive optionale Dienste eine „+ hinzufügen“-Kachel, die den Dienst
  freischaltet und sofort dorthin springt. Adressbuch erscheint hier absichtlich nie.
  Die Übersicht besteht jetzt in erster Linie aus den Aufgaben (dem Umfang des Fachs) als Kacheln: ein
  „Erledigt“/„Offen“-Feld, oder – ist die Aufgabe mit einem Lesenachweis-Pensum verknüpft (neues Feld
  `Aufgabe.pensum_id`, in `AufgabenPanel.vue` je Aufgabe per Dropdown wählbar) – der echte Lesestatus
  („Im Rückstand“ usw.) dieses Pensums statt eines einfachen Häkchens. `PUT /api/subjects/{id}/aufgaben/
  {aufgabe_id}/pensum` setzt/löst die Verknüpfung.
- [fertig] Fach-Kopf weiter minimalisiert: Titel größer, SE/Credits und der Status-Chip sind weg, nur noch ein
  schlichter Farbbalken (Farbe nach Fach-Status, Breite nach Gesamtfortschritt) – auf ausdrückliche Nachfrage so
  entschieden, nicht geraten. Die Reiter-Leiste zeigt entsprechend nur noch Übersicht/Aufgaben/Lesenachweis plus
  die aktivierten optionalen Dienste, auch hier mit größeren Symbolen; die obere App-Navigation (`AppNav.vue`)
  bekam ebenfalls größere Symbole.
- [fertig] Register-Export (CSV/Text) lässt die Register-Spalte weg, wenn ein einzelnes, schon gefiltertes
  Register exportiert wird (wie es die Oberfläche immer tut) – vorher stand in jeder Zeile derselbe Register-
  Name noch einmal. Nur beim (bisher nicht über die Oberfläche erreichbaren) Export über alle Register eines
  Fachs hinweg bleibt die Spalte zur Unterscheidung nötig (`entries_table(..., mit_register=register_id is None)`).

- [fertig] Fach-Kopf: Status-Chip und Prozentzahl stehen jetzt doch wieder neben dem Titel (nur der Farbbalken
  allein war zu wenig), SE/Credits bleiben aber weg. Aufgaben-Erledigt ist jetzt ein runder Haken-Knopf
  (`AppIcon name="haken"`, gefüllt/teal wenn erledigt, nur Umriss wenn offen) statt einer schlichten Checkbox.
  „PDF auswählen“ (Aufgabenblatt einlesen) steht als Knopf direkt neben „+ Neue Aufgabe“ im Kopf von „Umfang
  dieses Fachs“, die frühere eigene Einleitungsbox mit Erklärungstext fiel weg.
- [fertig] Workflow-Wechsel (auf Wunsch): Änderungen an diesem Projekt laufen ab jetzt über einen eigenen
  Branch + Pull Request + Review, nicht mehr direkt auf `main`. `gh` (GitHub-CLI) wurde dafür installiert.

- [fertig] Pensum-Kachel (`TaskCard.vue`) weiter ausgearbeitet: Eintragen-Formular zeigt den Buchnamen jetzt
  komplett (statt abgeschnitten), Seiten-Feld dafür schmaler, Datum nur noch ein Kalender-Symbol (öffnet den
  nativen Datumswähler über `showPicker()`), Eintragen ein Haken-Symbol statt Textknopf. Kopf zeigt nur noch
  Status (Frist fiel weg). Die reine „aus: Buch (x/y), …“-Textzeile ist jetzt je Buch eine eigene, schlichte
  Statusleiste mit Seitenzahl darüber; Einträge ohne Buch-Zuordnung (z. B. aus der Zeit vor einer Aufteilung in
  mehrere Bücher) laufen nicht mehr spurlos in den Gesamtfortschritt ein, sondern erscheinen sichtbar als „Ohne
  Buch zugeordnet“ mit ihrer Menge.

- [fertig] Bug behoben: `buch_id` eines Leseeintrags ging beim Speichern verloren (`JsonReadingRepository._to_dict`/
  `_from_dict` kannten das Feld nicht, obwohl Domäne/API es längst hatten) – ein Eintrag landete nach dem
  nächsten Laden immer bei „ohne Buch zugeordnet“, egal welches Buch beim Eintragen gewählt wurde. Dazu als
  Absicherung in `TaskCard.vue`: die Buch-Auswahl hat keine stille Vorauswahl mehr („Buch wählen“ als
  Pflicht-Option), Eintragen ohne gewähltes Buch wird jetzt abgelehnt statt stillschweigend ohne Zuordnung
  gespeichert zu werden. Neuer Regressionstest `lesenachweis/tests/test_json_repository.py` (Speichern + Laden
  mit `buch_id`, bisher gab es keinen Test fürs Repository selbst, nur mit einem In-Memory-Fake).

- [fertig] Lesenachweis: mehrere Durchgänge (passes > 1) jetzt mit je eigenem Stand, wie bei Büchern – im ersten
  Durchgang auf Seite 5 stehen und gleichzeitig im zweiten auf Seite 7 ist jetzt möglich. `ReadingEntry.durchlauf`
  (1-basiert, Default 1) hält fest, zu welchem Durchgang ein Eintrag gehört; `ReadingTask.durchlauf_done(n)` und
  `aktiver_durchlauf()` (der erste noch nicht abgeschlossene) in der Domäne. API liefert je Pensum eine
  `durchlaeufe`-Liste (`{nummer, done, total, abgeschlossen, aktiv}`). Oberfläche (`TaskCard.vue`): abgeschlossene
  Durchgänge nur als Zahl oben zusammengefasst („2 von 4 Durchgängen abgeschlossen“), nur der gerade laufende
  bekommt eine eigene Statusleiste, künftige (noch nicht erreichte) Durchgänge erscheinen gar nicht erst.
  Eintragen-Formular bekommt bei passes > 1 ein Durchgang-Dropdown (anders als beim Buch bewusst mit einer
  Vorauswahl – dem aus echten Daten berechneten aktiven Durchgang, kein Zufallswert).

- [fertig] Karteikarten doppelseitig drucken: `GET /api/karteikarten/decks/{id}/druckbogen` baut aus den Karten
  eines Fachs eine neue PDF-Seite mit reportlab (eigener Port `PrintRenderer`/Adapter `ReportlabPrintRenderer`,
  kein Overlay wie bei `pdfcreator` – hier wird von Grund auf gezeichnet). Raster 2×4 Karten je Bogen, je zwei
  PDF-Seiten im Wechsel (erst alle Vorderseiten des Bogens, dann alle Rückseiten) – beim doppelseitigen Drucken
  liegen so aufeinanderfolgende Seiten direkt richtig. Rückseite ist je Zeile spaltenverkehrt gezeichnet (passt
  zu „Wenden an der langen Kante“, der üblichen Standardeinstellung – bei „kurzer Kante“ zur Probe erst mit
  wenigen Karten drucken). `card.back` ist für alle Kartentypen schon der richtige Antworttext (bei Multiple
  Choice/Richtig-Falsch die richtige Antwort, nicht die Optionenliste), daher keine Sonderfälle im Renderer nötig.
  Dünne gestrichelte Schnittlinien je Karte. Oberfläche: Knopf „Als PDF drucken“ im Fach-Reiter Karteikarten,
  wie der PDF-Export beim Lesenachweis als Browser-Download (`flashcardService.drucken()`, eigener Fetch-Aufruf
  für die Binärdatei statt des gemeinsamen `createCall`, siehe `httpApi.js`).

- [fertig] Benutzerverwaltung wie bei der Finanzapp (`/Users/admin/finanzapp`, Vorbild begutachtet): auf der
  Konto-Seite ist das Admin-Recht jetzt eine Checkbox je Benutzer (statt nur beim Anlegen setzbar und danach
  ein reiner Anzeige-Chip) – `PUT /api/accounts/{username}/admin`, `AuthService.set_is_admin`. Der letzte Admin
  kann sich sein Admin-Recht nicht selbst nehmen (serverseitig erzwungen, wie bei der Finanzapp). Dazu „Passwort
  neu setzen“ je Benutzer: `POST /api/accounts/{username}/reset-password` erzeugt ein zufälliges temporäres
  Passwort, meldet das Konto überall ab (`SessionStore.delete_for_account`, neue Pflichtmethode am Port) und
  setzt `Account.muss_passwort_aendern`. Das temporäre Passwort steht einmalig in der Oberfläche (nicht
  geloggt) – der Admin kennt nie das endgültige Passwort, das sich der Benutzer selbst setzt. Beim nächsten
  Anmelden zeigt die Oberfläche statt der App erst `PasswortAendernPflichtView.vue` (temporäres Passwort als
  „bisheriges“ + neues zweimal, nutzt denselben `PUT /api/me/password`-Weg wie die normale Passwort-Änderung,
  die dabei das Flag löscht).
  Zusätzlich wie bei der Finanzapp: nach automatischer Abmeldung durch Inaktivität zeigt die Anmeldeseite jetzt
  einen Hinweis („Du wurdest nach 15 Minuten ohne Benutzung abgemeldet.“) statt kommentarlos zum leeren
  Login-Formular zurückzuspringen (`state/auth.js` `abmeldeHinweis`, gesetzt in `App.vue` `idleLogout()`,
  geleert beim nächsten erfolgreichen Login). Finanzapp selbst hat weder einen Vorab-Countdown/Warn-Dialog vor
  der automatischen Abmeldung noch einen Bestätigungsdialog beim manuellen Abmelden – beides bewusst nicht
  nachgebaut, das „Abmelden wie bei der Finanzapp“ bezog sich recherchiert auf genau diesen Hinweistext.

- [fertig] Noten: `note` (deutsche Notenskala 1,0 bis 5,0, optional) ist ein Feld am Fach im Kern (wie `se`,
  dieselbe Begründung: gehört zum Fach selbst, kein eigener Dienst nötig). Eintragbar im Fach-Bearbeiten-Formular
  (neben SE/Credits) und direkt im neuen globalen Reiter „Noten“ (`NotenView.vue`, Stift-Symbol je Fach-Kachel).
  Allgemeine Auswertung `GET /api/noten` (`SubjectService.notenuebersicht`): Durchschnitt über alle benoteten
  Fächer, gewichtet nach SE (Fach ohne SE zählt wie eine SE – dieselbe Regel wie bei der Aufgaben-Gewichtung:
  vorhandene Gewichte zählen mehr, fehlende wie ein normaler Anteil). „Noten“ steht in `RESERVED`, kein Dienst
  darf sich so nennen.

- [fertig] Neuer Dienst `bibel`: eine Bibel als PDF hinterlegen, auf die Bibelstellen in der ganzen App
  verweisen können – ein Klick führt direkt zur passenden Seite. Fachübergreifend wie `pdfcreator`/
  `aufgabenleser` (kein `panel`, kein Fach-Bezug), eigene Oberfläche `BibelView.vue` als globaler Reiter
  „Bibel“ im Kern-Frontend (nicht als iframe-`ui.html`, weil Upload + Seiten-Tabelle mehr Interaktion
  brauchen, als das UI-Kit der Dienst-Vorlage hergibt).
  - **Seiten-Erkennung** (`pdf_text.py`, `PypdfText.buchseiten_erkennen`): beim Hochladen zweistufig automatisch
    erkannt, auf welcher PDF-Seite jedes der 66 Bücher beginnt. 1) Jede Seite trägt in ihrer Kopfzeile die
    gedruckte Seitenzahl (z. B. „183“ oder bei einer Doppelseite „482 483“) – daraus eine Zuordnung gedruckte
    Seitenzahl → PDF-Seite; fehlt sie (Buch-Titelseiten zeigen oft keine eigene Seitenzahl), wird auf die
    nächstgelegene bekannte Seitenzahl hochgerechnet (höchstens 5 Seiten Abstand). 2) Ein „Inhaltsverzeichnis
    und Abkürzungen der Bücher des Alten/Neuen Testaments“ listet je Buch Name, Kurzname und gedruckte
    Seitenzahl – daraus mit Schritt 1 die PDF-Seite je Buch. Gegen die echte Schlachter-2000-PDF des Nutzers
    geprüft: alle 66 Bücher korrekt gefunden. Nur ein Vorschlag (wie die KI-Ergebnisse bei `pdfcreator`/
    `aufgabenleser`, siehe Entscheidungen) – von Hand korrigierbar über `PUT /api/bibel/buecher/{index}`,
    in `BibelView.vue` je Buch ein Stift-Symbol wie bei Fach/Pensum/Dozent.
  - **Verstext** (`verse_extractor.py`, `PypdfVerseExtractor`): liest zusätzlich den eigentlichen Bibeltext
    heraus, Buch für Buch innerhalb seines erkannten Seitenbereichs. Reine Textbereinigung, keine KI: Seitenzahl-
    Kopfzeilen, Fußnotenzeilen („a (1,26) hebr. …“) und Querverweiszeilen („Ps 104,2; Jos 45,7; 2Kor 4,6“)
    werden herausgefiltert (Letzteres über `find_book` – eine Zeile, die nur aus Buch+Zahl-Häppchen besteht,
    ist kein echter Verstext), Ligaturen (ﬂ, ﬁ, …) und Trennungen am Zeilenumbruch repariert. Versgrenzen
    erkennt man an der Zahl, die jeden Vers einleitet (Zeilenanfang oder nach Satzzeichen + 1-2 Leerzeichen
    mitten in der Zeile); ein unplausibler Zahlensprung (> 15, z. B. „782 Jahre“ in einem Stammbaum-Kapitel,
    wo auf das großgeschriebene deutsche Nomen ein falscher Treffer folgen könnte) zählt nicht als Versgrenze.
    **Bekannte Lücke:** Vers 1 eines Kapitels steht im Druck nie mit eigener Zahl da; am Kapitelwechsel gibt es
    dafür keine im Text sichtbare Markierung (Zwischenüberschriften lassen sich ohne Schriftart-Information aus
    der PDF nicht zuverlässig erkennen) – der unnummerierte Vers 1 jedes Kapitels (außer dem ersten eines
    Buches) hängt darum am Ende des letzten Verses des vorigen Kapitels, statt eine eigene Zeile zu sein.
    Gegen die echte Datei geprüft: Johannes korrekt in 21 Kapitel zerlegt, Joh 3,16 wortgenau extrahiert,
    insgesamt rund 25 000 von etwa 31 000 Versen gefunden (~82 %) – ein „Gerüst zum Prüfen und Nachbessern“,
    wie vom Nutzer so gewünscht, keine redaktionell geprüfte Ausgabe.
  - **Kapitel-Seite, wenn Vers 1 nicht bekannt ist**: Kapitel 1 eines Buches liegt genau auf dessen Startseite;
    andere Kapitel sind proportional zwischen dieser und der Startseite des nächsten Buches verteilt (nach
    Kapitelanteil, `Buch.chapters` – eine fest hinterlegte, bekannte Zahl je Buch) – nah dran, aber nicht exakt.
  - **Geschwindigkeit**: Das Herauslesen der Verse einer ganzen Bibel (hier 1396 Seiten) dauert 1-2 Minuten,
    zu lang für eine Antwort auf `POST /api/bibel/hochladen` (Proxy-Timeouts). Die Seiten-Erkennung selbst
    läuft darum im Thread-Pool (dauert nur Sekunden, blockiert aber sonst den ganzen Dienst, auch
    `/api/health`, wie der Ollama-Aufruf bei `pdfcreator`), das Herauslesen der Verse läuft zusätzlich als
    eigener, nicht abgewarteter Hintergrund-Thread – die Antwort auf das Hochladen kommt sofort mit den
    erkannten Buch-Seiten, `hat_verse` in der Antwort zeigt, ob die Verse schon fertig sind.
  - **Verknüpfung im Register**: Die Bibelstellen-Chips im Register-Reiter (`RegisterPanel.vue`) sind jetzt
    Knöpfe statt reiner Anzeige – ein Klick löst `GET /api/bibel/stelle?text=…` auf und öffnet
    `/api/bibel/datei#page=N` in einem neuen Tab (PDF-Fragment, vom Browser nativ unterstützt).

- [fertig] Bibel als Grundlage für Verknüpfungen bis auf Wortebene (auf Wunsch vorbereitet, noch ohne eigene
  Oberfläche dafür): jeder Vers hat jetzt eine stabile, kanonische Adresse (`domain/bible.py`, `Stelle.format()`,
  z. B. `Joh.3.16`; mit Wort `Joh.3.16.5` = 5. Wort dieses Verses) – `Vers.id` trägt sie, `parse_stelle()`
  liest sie wieder ein (anders als `parse_ref()`, das freien Text wie „Joh 3,16-18“ für die Seitensuche
  versteht, erwartet `parse_stelle()` immer genau diese Punkt-Schreibweise, nie einen Bereich: eine Stelle,
  an die man etwas anknüpft, ist immer genau eine Stelle).
  - `GET /api/bibel/wort?stelle=Joh.3.16.5` löst ein einzelnes Wort auf (samt dem ganzen Vers als Zusammenhang).
    Wörter werden nicht gespeichert, sondern bei Bedarf aus `Vers.text` zerlegt (`domain/models.py`, `woerter()`
    – an Leerraum, Satzzeichen bleiben am Wort), damit sich die Zahl nicht ändert, wenn man dieselbe Datei
    erneut hochlädt.
  - Neuer genereller **Verweis**-Mechanismus (`domain/models.py`, `Verweis`; `VerweisRepository`): ein Verweis
    hat `stelle` (die kanonische Adresse), `art` (freier Text, keine feste Liste – „register-eintrag“, „notiz“,
    „frage“, „wortstudie“, was auch künftig dazukommt), `referenz` (eine ID/Kurzbeschreibung des verweisenden
    Dings – der `bibel`-Dienst kennt die anderen Dienste nicht, siehe Regeln) und optional `titel`.
    `POST /api/bibel/verweise`, `GET /api/bibel/verweise?stelle=…` (Rückwärtssuche: was zeigt hierher?),
    `DELETE /api/bibel/verweise/{id}`. Bewusst noch nicht ans Register oder sonst wohin angeschlossen (reine
    Vorbereitung) – das Register verlinkt weiterhin nur zur Seite, nicht als `Verweis`-Eintrag.
  - 38 Bibel-Dienst-Tests grün (15 neue: `Stelle`-Format/Parsing, `woerter()`/`Vers.wort()`, `wort()`- und
    `verweis_*`-Anwendungsfälle). Gegen die echte Schlachter-PDF nachgerechnet: `Joh.3.16.5` löst korrekt zu
    „Gott“ auf.

- [fertig] Bibel lesen (die Bibel als Grundlage, nicht nur als PDF-Seitenlink): neuer Anwendungsfall
  `BibelService.nachschlagen(text)` (`application/services.py`) löst eine frei eingegebene Stelle wie
  „Joh 3,16“ über `parse_ref` + das schon vorhandene `kapitel()` auf und liefert das GANZE Kapitel mit
  Verstext dazu `markiert` – der angefragte Vers zum Hervorheben, `None` bei einer reinen Kapitelangabe
  („Ps 23“). Dafür kennt `BibleRef` (`domain/bible.py`) jetzt auch den ersten genannten Vers; nebenbei einen
  bis dahin unbemerkten Fehler behoben: bei den `SINGLE_CHAPTER`-Büchern (Obd, Phlm, 2Joh, 3Joh, Jud) wurde
  die einzige Zahl („Jud 5“ = Vers 5) zwar richtig als Kapitel 1 erkannt, der Vers selbst aber verworfen.
  Route `GET /api/bibel/nachschlagen`. Zeigt bewusst den Text selbst, nie eine PDF-Seite – `stelle()`/
  `GET /api/bibel/stelle` bleiben unverändert für den Seiten-Link aus dem Register.
  Oberfläche (`BibelView.vue`, Abschnitt „Lesen“, nur sichtbar sobald Verse eingelesen sind): Eingabefeld für
  eine Bibelstelle (ruft `nachschlagen`) und ein Buch-Dropdown zum Durchlesen ab Kapitel 1 (ruft `kapitel`,
  ohne Markierung); das gefundene Kapitel steht direkt auf der Seite in eigener, gut lesbarer Typografie
  (Serifenschrift, große Zeilenhöhe, Verszahlen als kleine hochgestellte Ziffern, der nachgeschlagene Vers
  farblich hervorgehoben) – kein PDF-Embed. Pfeile links/rechts blättern Kapitel für Kapitel innerhalb des
  gewählten Buchs (am Buchanfang/-ende deaktiviert).

- [fertig] Neuer Dienst `bibliothek`: eigener Bücherbestand (Bücherkatalog), unabhängig vom Fach – Titel,
  Autor, Verlag, Jahr, ISBN, Standort, Notiz; beliebig vielen Fächern zuordenbar (wie Dozenten im Adressbuch:
  eigene Zuordnungsliste je Buch, löscht der Kern ein Fach, bleibt das Buch). Ausleihe: `ausleihen_an`/
  `ausleihen`/`zurueckgeben` (wer ein Buch hat, einfacher Name statt eigenem Konto). Fachübergreifend wie
  `pdfcreator`/`aufgabenleser` (kein `panel`, eigene Oberfläche `BibliothekView.vue` als globaler Reiter).
  - **Gescannte Bücher per KI durchsuchbar machen**: Original-PDF hochladen (`POST /api/bibliothek/buecher/{id}/datei`,
    multipart, über `FileSystemDateiSpeicher`/`storage.py` wie bei `skripte`), dann „Text erkennen“ (`POST
    .../text-erkennen`) – liest je Seite das größte eingebettete Bild heraus (`PypdfBildExtraktor`), schickt es
    an ein Ollama-Vision-Modell (`OllamaOcrKI`, eigener `OLLAMA_VISION_MODEL`, Default `llama3.2-vision` – ein
    reines Textmodell wie bei `pdfcreator`/`aufgabenleser` versteht keine Bilder), und legt den erkannten Text
    als unsichtbare Textebene über die Original-Seite (`ReportlabTextPdfBauer`, `reportlab` `beginText()` +
    `setTextRenderMode(3)`, dann mit `pypdf` zusammengeführt) – Original bleibt optisch unverändert, die neue
    Text-PDF (`GET .../text-datei`) ist durchsuchbar/kopierbar. Wie bei der Bibel-Verse-Erkennung läuft das
    Erkennen (ein KI-Aufruf je Seite, dauert bei einem ganzen Buch mehrere Minuten) als eigener, nicht
    abgewarteter Hintergrund-Thread (`threading.Thread(daemon=True)`), die Antwort auf das Auslösen kommt sofort
    (202); kein Live-Fortschritt in der Oberfläche, man lädt nach ein paar Minuten neu. Ohne `OLLAMA_URL` bleibt
    es bei `NullOcrKI` (Fehlermeldung bei Aufruf) – wie bei `pdfcreator` ist das Hochladen selbst davon unberührt.
  - 17 Dienst-Tests grün (Service mit In-Memory-Fakes + Adapter-Tests gegen echte, synthetisch erzeugte PDFs
    mit eingebetteten Bildern – bestätigen u. a., dass die unsichtbare Textebene mit `pypdf.extract_text()`
    tatsächlich auffindbar ist).

- [fertig] Neuer Dienst `schnelllesen`: Speedreading-Training nach der tatsächlichen 3-2-1-Methode. Runde 1:
  3 Minuten frei im ganzen Kapitel lesen, danach auf das letzte gelesene Wort klicken ("wie weit bin ich
  gekommen") – dieser Abschnitt (`Einheit.segment_woerter`, Wortzahl bis dahin) ist ab Runde 2 der GANZE
  Text: Runde 2 (2 Minuten) und Runde 3 (1 Minute) zeigen nur noch genau diesen, schon bekannten Abschnitt,
  man liest ihn also zweimal erneut, in immer weniger Zeit (`Einheit.text_fuer_runde(runde)`). Fachübergreifend
  wie `bibel` (kein `panel`, eigene Oberfläche `SchnelllesenView.vue` als globaler Reiter, Symbol `stoppuhr`).
  Eigene, gekürzte Kopie von `domain/bible.py` (nur Buch + Kapitelzahl, siehe Entscheidungen) – Buch/Kapitel-
  Auswahl kommt darüber aus dem Dienst selbst (`GET /api/buecher`). Holt sich den Verstext eines Kapitels
  direkt vom Bibel-Dienst (`HttpBibelQuelle`, `BIBEL_URL`, Default `http://bibel:8000`) – ein direkter
  Dienst-zu-Dienst-Aufruf im Docker-Netz wie bei `pdfcreator`/`aufgabenleser` zu Ollama, nicht über den Kern
  (der Login verlangt). `Durchgang.woerter` hält je Runde die für `wpm` (Wörter pro Minute) maßgebliche
  Wortzahl (Runde 1: wie weit gekommen, ab Runde 2: die Länge des Abschnitts) – wird aus der gespeicherten
  Wortzahl berechnet, nicht erneut vom Bibel-Dienst nachgefragt, bleibt also auch stabil, falls sich dessen
  Text später ändert. Die Oberfläche misst die Zeit selbst (Timer im Browser, kein serverseitiger Countdown):
  Runde 1 stoppt automatisch nach 3 Minuten und zeigt den Text dann klickbar Wort für Wort; ab Runde 2 bleibt
  das „Fertig“ dem Lesenden überlassen, auch über das Ziel hinaus (zeigt dann rot an). Verlauf vergangener
  Einheiten mit Lösch-Knopf unterhalb des laufenden Trainings.
  `neuer-dienst.sh` nebenbei repariert: es hängte den neuen Dienst immer ans Dateiende von
  `docker-compose.override.yml` an, was bei einem bestehenden `networks:`-Schlüssel am Dateiende (wie bei `ki`
  durch `pdfcreator`/`aufgabenleser`/`bibliothek`) den neuen Dienst fälschlich dort einhängte (kaputtes YAML) –
  fügt jetzt direkt nach `services:` ein.

- [fertig] PDFs direkt im Browser drucken UND herunterladen (statt nur erzwungenem Download): gemeinsame
  Funktion `kern/frontend/src/application/pdf.js` (`fensterOeffnen`/`pdfZeigen`) – öffnet die PDF-Datei in
  einem neuen Reiter, wo der Browser seine eigene PDF-Ansicht mit Drucken- und Herunterladen-Knopf mitbringt,
  statt sie wie bisher sofort als Datei zu speichern. Das Fenster muss schon offen sein, BEVOR die Datei beim
  Server abgeholt wird (`fensterOeffnen()` synchron im Klick-Handler, bevor das `await` der eigentlichen
  PDF-Erzeugung läuft) – sonst blocken Safari und manche Pop-up-Blocker das Fenster, weil die „Nutzeraktion“ mit
  der ersten asynchronen Anfrage als verbraucht gilt. Blockt der Browser trotzdem, lädt `pdfZeigen` ersatzweise
  herunter (nichts geht verloren). Eingesetzt bei Karteikarten-Druckbogen (`DeckPanel.vue`) und beim
  Lesenachweis-PDF-Export (`TaskCard.vue`, `ReadingPanel.vue`).
  Dabei auch den bisher nur lokal (nicht committeten) Karteikarten-Druckbogen fertiggestellt: eigener
  `PrintRenderer`-Port, `ReportlabPrintRenderer` zeichnet 2×4-Raster je Bogen, Vorder-/Rückseiten im Wechsel
  (Rückseite spaltenverkehrt je Zeile, passt zu „Wenden an der langen Kante“), `GET /api/karteikarten/decks/
  {id}/druckbogen`.

- [fertig] Der Karteikarten-Druckbogen (siehe oben) lag auf einem eigenen Branch (`pdf-drucken-im-browser`),
  der nie in diesen Arbeitsbranch gemergt wurde – im Code fehlte die Funktion deshalb komplett, obwohl diese
  Datei sie schon als fertig führte. Nachträglich per `git cherry-pick` nachgeholt. Dabei auf Wunsch gleich auf
  A7 umgestellt: `CELL_W`/`CELL_H` in `print_renderer.py` sind jetzt exakt 105 x 74 mm (A7 quer) statt aus der
  A4-Seite mit 28pt Rand berechnet – 2 Spalten x 105 mm treffen die A4-Breite (210 mm) genau, 4 Zeilen x 74 mm
  die A4-Höhe (297 mm) fast genau, die Karten füllen das Blatt also randlos („platt voll“, auf Wunsch).
- [fertig] Druckbogen weiter ausgearbeitet: Format wählbar, A7 (2x4, 8 Karten je Bogen) oder A8 (4x4, 16
  Karten je Bogen). `FORMATE`-Dict in `print_renderer.py`, `ReportlabPrintRenderer.druckbogen(cards, format)`,
  durchgereicht über `FlashcardService.druckbogen` und `GET .../druckbogen?format=a7|a8`. Dropdown neben
  „Als PDF drucken“ in `DeckPanel.vue`. Dazu jede Karte oben links mit laufender Nummer (auf Vorder- UND
  Rückseite dieselbe, hilft beim Zuschneiden/Sortieren) und größere Schrift (`FONT_SIZE` 11 auf 13, auf Wunsch
  „dürfen ruhig mehr Zeilenumbrüche haben“ – kein automatisches Verkleinern bei langem Text, wächst einfach
  in die Höhe).
- [fertig] A8 druckt jetzt auch quer (auf Wunsch, „immer quer drucken“): Zelle 74 x 52 mm (statt 52 x 74 mm
  hochkant), dafür die ganze Seite quer gedreht (`landscape(A4)`, 297 x 210 mm) statt der bisherigen A4-Seite
  hochkant – 4 Spalten x 74 mm treffen die (jetzt breitere) Seite fast genau, 4 Zeilen x 52 mm die (jetzt
  niedrigere) Höhe fast genau, weiterhin 16 Karten je Bogen. Ohne die gedrehte Seite blieben bei quer-Zellen
  mehrere Zentimeter Papier ungenutzt. `FORMATE[format]["page"]` hält jetzt die Seitengröße pro Format,
  `canvas.Canvas(..., pagesize=...)` nutzt sie statt der festen `A4`-Konstante.
- [fertig] Register-Eintrag bearbeiten: bisher gab es nur Anlegen (ergänzt Stellen bei gleichem Namen) und
  Löschen, keine Möglichkeit, Name oder Stellen eines bestehenden Eintrags zu ändern, ohne ihn zu löschen und
  neu anzulegen. Neuer Anwendungsfall `RegisterService.update_entry` (ersetzt Name und Stellen vollständig,
  anders als `add_entry`, das nur ergänzt), Route `PUT /api/register/entries/{id}`. Name muss weiterhin im
  Register eindeutig sein (der bearbeitete Eintrag selbst zählt dabei nicht mit). Oberfläche
  (`RegisterPanel.vue`): „Bearbeiten“-Knopf neben „Löschen“ öffnet ein Inline-Formular an derselben Stelle
  (Name + Bibelstellen, wie beim Anlegen), „Speichern“/„Abbrechen“.

- [fertig] Arbeitspaket B – Konkordanz & Stichwortsuche (Erweiterung Bibel-Dienst): `GET /api/bibel/suche?wort=…`
  durchsucht den schon eingelesenen Verstext aller Bücher/Kapitel (Teilstring, Groß/Klein egal) und liefert
  Fundstellen (kanonische Stelle, Buch, Kapitel/Vers, dazu `kontextsatz` – der Satz aus dem Verstext, der das
  Suchwort enthält, einfache Trennung an Punkt/Ausrufe-/Fragezeichen statt echter Sprachanalyse). Auf 200
  Treffer begrenzt (`BibelService.suche(wort, limit=200)`), keine Volltextsuch-Engine nötig. Dafür neuer Port
  `VersRepository.alle()` (alle Verse, sortiert nach Buch/Kapitel/Vers) – Grundlage auch für Paket D.
  Oberfläche (`BibelView.vue`, Abschnitt „Konkordanz“ unterhalb von „Lesen“): Suchfeld, Trefferliste mit
  Kontextsatz, Klick springt ins gelesene Kapitel (bestehende `kapitel()`-Anzeige, Treffer-Vers statt einer
  nachgeschlagenen Stelle hervorgehoben).

- [fertig] Arbeitspaket C umgesetzt: Koordinaten je Register-Eintrag (`RegisterEntry.lat`/`lon`, optional,
  `.get(..., None)` – alte Daten ohne diese Felder bleiben gültig). Von Hand eingetragen, keine Geocoding-API
  verdrahtet: ein Textfeld „Breite, Länge“ im Eintragsformular (`parseKoordinaten` im Frontend zerlegt es),
  genauso beim nachträglichen Ändern (neuer Endpunkt `PUT /api/register/entries/{id}/location`,
  `RegisterService.set_location`, rührt Name/Stellen nicht an). `add_entry` setzt Koordinaten nur, wenn
  angegeben – beim bloßen Ergänzen weiterer Stellen zum selben Namen bleiben vorhandene Koordinaten unangetastet.
  Kartenausschnitt in `RegisterPanel.vue`: ein einzelnes statisches OpenStreetMap-Kachelbild (eigene Berechnung
  der Kachel-Nummer aus Breite/Länge, kein zusätzliches Paket) plus Link zum vollen Kartenausschnitt auf
  openstreetmap.org – bewusst kein `<iframe>` (Datenschutz/CSP: kein fremdes Dokument im eigenen Origin).

- [fertig] Neuer Dienst `predigten`: Predigt-/Schreibarchiv (Arbeitspaket E), nach dem Vorbild von `bibliothek`
  (Datei-Upload über `storage.py`/`FileSystemDateiSpeicher`) für den Upload-Teil, aber fachübergreifend wie
  `bibel`/`schnelllesen` (kein `panel`, keine Fach-Zuordnung, die drei Pflicht-Endpunkte des Fach-Vertrags sind
  reine No-ops). Ein Eintrag hat Titel, optionales Datum/Prediger/Notiz, optional eine hochgeladene Datei (PDF,
  genau eine je Predigt – anders als bei `bibliothek` kein Original/Text-Paar, siehe Texterkennung unten) und
  beliebig viele Bibelstellen.
  - **Verweis beim Bibel-Dienst**: eine frei eingegebene Stelle ("Joh 3,16", auch nur "Ps 23" – zeigt dann auf
    deren ersten Vers, ein Verweis braucht immer genau eine Stelle, siehe Entscheidungen) wird über die eigene
    Kopie von `domain/bible.py` (wie bei `bibel`/`register`/`schnelllesen`) in die kanonische Adresse
    übersetzt und direkt beim Bibel-Dienst angemeldet (`POST /api/verweise`, `art="predigt"`,
    `referenz=<predigt-id>`, `HttpBibelVerweise` in `app/adapters/outbound/bibel_client.py`, `BIBEL_URL` – nach
    dem Vorbild von `schnelllesen`s `HttpBibelQuelle` für den direkten Dienst-zu-Dienst-Aufruf im Docker-Netz).
    Die zurückgegebene Verweis-ID merkt sich die Predigt (`Predigt.verweis_ids`, Stelle -> ID), um beim
    Bearbeiten (gestrichene Stelle) oder Löschen der Predigt den zugehörigen Verweis gezielt wieder zu
    entfernen (`DELETE /api/verweise/{id}` beim Bibel-Dienst). Ist der Bibel-Dienst nicht erreichbar, bricht
    das weder das Anlegen noch das Bearbeiten/Löschen der Predigt ab (Fehler wird nur geloggt) – wie der
    Ollama-Aufruf bei `pdfcreator` ist der Verweis eine Zusatzleistung, kein Pflichtteil.
  - **Bewusst ausgelassen**: Texterkennung (OCR) für gescannte Predigten, wie sie `bibliothek` hat
    (Ollama-Vision-Modell + unsichtbare Textebene) – würde den Rahmen des ersten Durchgangs sprengen, kann bei
    Bedarf nach demselben Muster nachgerüstet werden (`BildExtraktor`/`OcrKI`/`TextPdfBauer`-Ports kopieren).
    Darum auch nur eine Datei je Predigt (kein Original/Text-Paar wie bei `bibliothek`).
  - Oberfläche: neuer globaler Reiter „Predigten“ (`PredigtenView.vue`, Symbol `predigten`, angelehnt an
    `BibliothekView.vue`), Liste mit Anlegen-Formular hinter einem Knopf (wie bei Dozenten/Pensen), Bibelstellen
    als Freitext-Feld (eine je Zeile oder durch Komma getrennt, `predigtenService.js`
    `stellenAusText`/`stellenZuText`), Datei-Upload wie bei `bibliothek`.
  - Nebenbei repariert: `neuer-dienst.sh` schlug auf diesem Mac fehl (`awk -v` mit einem mehrzeiligen Wert –
    "newline in string", ein BSD-awk-Problem, GNU-awk kennt es nicht). Der Einbau des neuen Dienst-Blocks in
    `docker-compose.override.yml` läuft jetzt über eine Block-Datei + `sed … r …` statt `awk -v`, portabel auf
    beiden Plattformen.

- [fertig] Arbeitspaket A umgesetzt – neuer Dienst `notizen`: eigene Gedanken an einer Bibelstelle. Ein
  `Kommentar` hat `stelle` (kanonische Adresse wie „Joh.3.16“), `text`, `erstellt` und `verweis_id`. Beim
  Anlegen meldet der Dienst sich direkt beim Bibel-Dienst als `Verweis` an (`POST /api/verweise`, `art=
  "kommentar"`, `referenz=<kommentar-id>`, `BIBEL_URL`, wie `schnelllesen` → `HttpBibelQuelle`): prüft dort
  zugleich die Stelle (`parse_stelle`) und liefert bei einer unbekannten Stelle 422 – dieser Fehler wird
  durchgereicht, der Kommentar bleibt dann ungespeichert. Ist der Bibel-Dienst nicht erreichbar, wird der
  Kommentar trotzdem gespeichert, nur `verweis_id` bleibt `None` (`NullBibelVerweise`, wie `NullBibelQuelle`
  bei `schnelllesen`). Löschen eines Kommentars löst auch den Verweis wieder auf. Fachübergreifend wie
  `bibel`/`schnelllesen` (kein `panel`, keine Fach-Daten, nur die drei Pflicht-Endpunkte als No-ops).
  Oberfläche: neuer globaler Reiter „Notizen“ (`NotizenView.vue`, analog `SchnelllesenView.vue`) – Bibelstelle
  frei eintippen (`bibel.nachschlagen(text)` löst sie auf, die kanonische Adresse baut das Frontend selbst aus
  `buch`/`kapitel`/`markiert` zusammen, kein eigener Stellen-Parser im Frontend nötig), Kommentar schreiben,
  Liste bisheriger Kommentare zu dieser Stelle.
- [fertig] Neuer Dienst `fragenki` (Arbeitspaket D): schlägt zu einem gewählten Bibelkapitel 3-5
  Verständnisfragen vor (Ollama, wie `aufgabenleser`/`pdfcreator`: `OLLAMA_URL`/`OLLAMA_MODEL`, 180 Sekunden
  Zeitlimit, ohne `OLLAMA_URL` liefert `/api/generieren` 422, da die KI hier der ganze Zweck ist). Holt sich
  den Verstext des Kapitels direkt vom Bibel-Dienst (`BIBEL_URL`, wie `schnelllesen` → `HttpBibelQuelle`,
  eigene eingebettete Kopie von `domain/bible.py`). Ergebnis ist IMMER nur ein Vorschlag (siehe Entscheidungen):
  die KI liefert sicher nur die Frage, keine zuverlässige Antwort dazu – die rohe KI-Antwort bleibt in einem
  Klapptext sichtbar, auch ohne gültiges JSON. Fachübergreifend wie `aufgabenleser`/`schnelllesen` (kein
  `panel`, nur die drei Pflicht-Endpunkte als No-ops). Oberfläche: neuer globaler Reiter „Fragen und KI“
  (`FragenKiView.vue`) – Buch/Kapitel wählen, Fragen generieren, je Vorschlag ein Kontrollkästchen und ein
  Antwortfeld (die Antwort trägt der Nutzer selbst ein), dann Fach wählen und die ausgewählten Fragen als
  Karteikarten anlegen (Frontend-Orchestrierung über die bestehende Karteikarten-API des Kerns, Deck-ID =
  Fach-ID, wie `AufgabenPanel.vue` es für Aufgaben/Lesepensen macht).
  Nebenbei behoben: `neuer-dienst.sh` schlug auf macOS fehl (`awk: newline in string`) – das installierte
  BSD-awk ("one true awk") bricht bei `-v` mit einem mehrzeiligen String ab, anders als gawk. Der Dienst-Block
  kommt jetzt über eine Temp-Datei (`getline … < bf`) statt über `-v block="$block"` ins Skript, das läuft auf
  beiden awk-Varianten.
- [fertig] Arbeitspaket F umgesetzt: neuer Dienst `glossar` für griechische Wörter (Transliteration, Erklärung,
  beliebig viele Bibelstellen). Fachübergreifend wie `bibel`/`bibliothek`/`schnelllesen` (kein `panel`, die drei
  Pflicht-Endpunkte als No-ops). Jede Bibelstelle eines Eintrags legt beim Anlegen/Ändern einen Verweis
  (`art="glossar"`, `referenz=<eintrag-id>`) beim Bibel-Dienst an (`HttpBibelVerweise`, `BIBEL_URL`, direkter
  Dienst-zu-Dienst-Aufruf wie `HttpBibelQuelle` bei `schnelllesen`) – best effort: ist der Bibel-Dienst kurz
  nicht erreichbar, bleibt die Stelle am Eintrag trotzdem erhalten (`GlossarService._verweis_anlegen_sicher`,
  nur geloggt, nicht geworfen), der Verweis-Eintrag beim Bibel-Dienst selbst ist nur eine Randnotiz für „was
  verweist hierher?“. Beim Ändern/Löschen eines Eintrags werden nicht mehr genannte Stellen dort wieder entfernt
  (Abgleich über die gespeicherte `verweis_id` je Stelle). Eigene Kopie von `domain/bible.py` wie bei `bibel`
  (Entscheidungen „Bibel als Grundlage“) – Eingabe als freier Text („Joh 3,16“), intern als kanonische Adresse
  gespeichert (`Stelle.format()`, „Joh.3.16“); ein Verweis braucht immer einen Vers, ein reines Kapitel wird
  abgelehnt. 26 Backend-Tests grün (Anwendungsfälle inkl. Best-effort-Verhalten, JSON-Repository, Bibel-Parser).
  Oberfläche: neuer globaler Reiter „Glossar“ (`GlossarView.vue`, Symbol in `AppIcon.vue`/`AppNav.vue`):
  alphabetische Liste mit Suchfeld (filtert Wort/Transliteration/Erklärung), Anlegen/Bearbeiten hinter einem
  Knopf (wie bei Fächern/Pensen/Dozenten), Bibelstellen als anklickbare Chips – Klick wandelt die kanonische
  Adresse in die von `/api/bibel/stelle` erwartete Schreibweise um (`Joh.3.16` → `Joh 3,16`) und öffnet wie im
  Register-Reiter die passende PDF-Seite in einem neuen Tab. Komplette CRUD- und Verweis-Lebenszyklus-Prüfung
  (Anlegen/Ändern/Löschen, Verweis-Anlage und -Aufräumen beim Bibel-Dienst, Chip-Auflösung) über die laufenden
  Container per `curl` bestätigt; die interaktive Oberfläche selbst zeigte beim Klick-Testen in diesem
  Docker-Stack wiederholt kurzzeitige 401-Aussetzer, die sich per `curl` und per direktem `fetch()` aus der
  Seite heraus nicht reproduzieren ließen (Sitzungs-Cookie bei schnell aufeinanderfolgenden Aufrufen stabil,
  erst bei mit Pausen simulierten Klicks betroffen) – naheliegend eine Eigenheit der automatisierten
  Browser-Vorschau unter der Systemlast der parallel laufenden Docker-Builds mehrerer Geschwister-Sitzungen,
  keine Serverseite (`MemorySessionStore`) betroffen.
- [fertig] Reiter-Symbole einzeln durchgegangen (Nutzer entschied je Symbol „lassen“ oder „ändern“, anhand
  gerenderter Bilder, nicht geraten): geändert wurden Fächer (Stapel), Bibel (Buch mit Kreuz), Schnelllesen
  (Tempomesser, neuer Name `tempo`; `stoppuhr` bleibt für die Zeitanzeige in `SchnelllesenView.vue`), Predigten
  (Megafon), Notizen (Notizzettel), Fragen und KI (Funken, Name `funken` statt `fragezeichen`) und Glossar
  (Omega). Unverändert: Karten, Noten, Bibliothek, Adressbuch. Alle bleiben zentral in `AppIcon.vue`.
- [fertig] Bibel als Bücherregal (`BibelView.vue`, Abschnitt „Lesen“): die 66 Bücher stehen als Buchrücken auf zwei
  Regalen (Altes/Neues Testament, genau zwei Bretter, je Testament eine Reihe, die bei schmalem Fenster seitlich scrollt), in drei Dicken nach Länge – bis 8 Kapitel dünn, bis 29
  mittel, ab 30 dick (`dicke()`, Breite per `RUECKEN`; Vorbild war das Bibliothek-Symbol auf Wunsch des Nutzers).
  Klick auf ein Buch wählt es nur aus (lädt noch kein Kapitel), darunter erscheint die Kapitelleiste 1…n, ein Klick
  auf eine Nummer zeigt das ganze Kapitel mit den bestehenden Vor-/Zurück-Pfeilen. Ersetzt das Dropdown „Buch
  durchlesen“; „Bibelstelle nachschlagen“ und die Konkordanz bleiben. Dafür liefert `GET /api/bibel/index` jetzt je
  Buch `kapitel_gesamt` (`index_out`, Test in `bibel/tests/test_api.py`).

- [fertig] Skripte: Word-Dateien (.docx) lassen sich wie PDFs direkt im Reiter lesen. Der Browser kann .docx nicht
  selbst anzeigen, darum zeichnet `docx-preview` (mit `jszip`, beides lokal unter `kern/frontend/public/vendor/`, kein
  Fremdserver) die Datei im Browser (`ui.html` des Skripte-Dienstes, lädt die Bibliotheken erst beim ersten Öffnen).
  Das alte `.doc`-Format kann die Bibliothek nicht: dort ist „Öffnen“ deaktiviert, Herunterladen geht weiter.
  Upload-Limit nun 200 MB (Dienst und nginx, siehe oben), vorher stoppte nginx schon bei 1 MB mit 413.

- [fertig] Skripte: Fragenlisten automatisch zu Karteikarten (PDF, Word .docx, Pages). Je Datei der Knopf „Fragen →
  Karteikarten“: `GET /api/skripte/{id}/fragen` liest die Datei (`DateiLeser`-Port, Adapter `datei_leser.py`: pypdf,
  `word/document.xml`, bei Pages die eingebettete `QuickLook/Preview.pdf`) und `domain/fragen.py` erkennt die Fragen
  – reine Textbearbeitung, keine KI. Mit Nummern („1. …“, Zeilenumbruch/Silbentrennung mitten in der Frage, doppelte
  „1.“ stört nicht, eine Bibelstelle wie „2,42-47“ am Zeilenanfang zählt nicht als neue Frage); ohne Nummern
  (Word-Listen mit automatischer Nummerierung: die Zahlen stehen nicht im Text) ist jeder Absatz eine Frage. Die
  Oberfläche (`ui.html` im Reiter) zeigt die Fragen als Liste (abwählbar, je Frage ein optionales Antwortfeld) und legt
  sie über die Karteikarten-API des Fachs an (Deck-ID = Fach-ID, wie bei `FragenKiView`); schon vorhandene Fragen
  (gleiche Vorderseite) werden übersprungen, ein zweiter Klick legt also nichts doppelt an. Die Fragenliste enthält
  keine Antworten: ohne eingetragene Antwort steht auf der Rückseite „(Antwort noch nicht eingetragen)“ (eine
  Karteikarte braucht eine Rückseite; Karten lassen sich bisher nicht nachträglich bearbeiten, nur löschen).
  Pages-Dateien zeigt „Öffnen“ über `GET /api/skripte/{id}/vorschau` an (die eingebettete PDF-Vorschau; ob Pages
  darin das ganze Dokument oder nur die erste Seite ablegt, hängt von der Pages-Version ab, ohne Vorschau kommt eine
  klare Fehlermeldung). Gegen die echte „Fragen Apostelgeschichte“ geprüft: PDF und docx liefern beide dieselben 55 Fragen.

- [fertig] Skripte: Text in gescannten PDFs markieren und kopieren. Das Skript des Nutzers bestand nur aus Seitenbildern
  (keine Textebene), darum ging weder Markieren noch Kopieren. Knopf „Text erkennen“ je PDF (`POST /api/skripte/{id}/
  text-erkennen`, 202): `ocrmypdf` + Tesseract (deutsch) laufen lokal im Container des Skripte-Dienstes (Dockerfile
  installiert sie per apt, keine KI/Ollama nötig, anders als `bibliothek`), legen eine unsichtbare Textebene über die
  Bilder – Aussehen bleibt gleich. Läuft als eigener Hintergrund-Thread (ein ganzes Skript braucht Minuten), Status
  (`text_status`: keine/laeuft/fertig/fehler) steht nur im Speicher, die Oberfläche fragt alle 5 Sekunden nach. Das
  Ergebnis liegt als `<id>.text` neben dem Original; `GET .../datei` zeigt die Textfassung, `?original=1` (Herunterladen)
  immer die hochgeladene Datei. Auch „Fragen → Karteikarten“ liest die Textfassung, wenn es sie gibt.

- [fertig] Skripte: Karten aus Druckbogen, Bild und Fragenliste übernehmen, als Set speichern. Der Knopf heißt jetzt „Karten
  übernehmen“ (`GET /api/skripte/{id}/karten`). Erkennt drei Dinge: (1) einen **Druckbogen der App** („Als PDF drucken“,
  A7/A8) – `domain/druckbogen.py` liest Textstücke mit Lage und Schriftgröße (pypdf-Visitor), die kleine Nummer oben links
  (8 pt) gehört zur Karte, Text wird der Nummer links oberhalb zugeordnet; Vorder- und Rückseite werden über die NUMMER
  gepaart (erstes Vorkommen = Frage, zweites = Antwort), nicht über die Lage, weil die Rückseiten je Zeile
  spaltenverkehrt gedruckt sind. So kommen Fragen MIT Antworten zurück; (2) eine **Fragenliste** (PDF/Word/Pages, ohne
  Antworten, siehe oben); (3) ein **Bild** (PNG/JPG, z. B. Bildschirmfoto einer nummerierten Liste): `tesseract` im
  Container liest es (deutsch), danach läuft derselbe Fragen-Erkenner. Kopfzeile des Bildschirmfotos vor der ersten
  Nummer fällt weg, ein abgeschnittener Rest am unteren Rand kann an der letzten Frage hängen – darum sind die Fragen in
  der Vorschau bearbeitbar. Die Vorschau hat „Verwerfen“ (schließt, legt nichts an) und „Als Set speichern“.
  **Set**: `Card.set_name` (optional, `.get(..., "")`, alte Karten ohne Set bleiben gültig), Vorgabe = Dateiname ohne
  Endung. Die Kartenliste (`DeckPanel.vue`) zeigt je Karte ihre **Nummer** (Platz im Fach, dieselbe Zählung wie auf dem
  Druckbogen), das Set als Marke und einen Set-Filter. Gedruckt wird weiterhin das ganze Fach.

- [fertig] Skripte: Umlaute gingen beim Karten-Erkennen verloren („begrnde“, „Jnger“). Ursache: „Text erkennen“ lief auch auf
  einem PDF, das schon echten Text hat; `ocrmypdf` schreibt standardmäßig über Ghostscript nach PDF/A um, und das hat dort die
  Umlaute aus dem Text gelöscht – die Karten wurden dann aus dieser verdorbenen Textfassung gelesen. Behoben dreifach:
  (1) `--output-type pdf` (kein PDF/A mehr), (2) Fragen/Karten werden immer aus dem Original gelesen, die Textfassung nur,
  wenn das Original keinen Text hat (gescannt), (3) „Text erkennen“ lehnt PDFs ab, die schon Text haben
  (`DateiLeser.hat_text`). Die verdorbene Textfassung der Fragenliste wurde gelöscht. Lehre: echter Text im Original schlägt
  jede Texterkennung.

- [fertig] Skripte: Aktionen als Symbole statt Text (Öffnen = Auge/durchgestrichenes Auge, Text erkennen = Scan, Karten übernehmen
  = Karten, Herunterladen, Löschen = Papierkorb, Hochladen). Dafür hat das UI-Kit der Plugin-Dienste jetzt `UIKit.icon(name)`
  und `UIKit.setIcon(knopf, name, beschriftung)` (`ui-kit.js`, Pfade wie in `AppIcon.vue`, Klasse `.uk-icon-btn` in
  `ui-kit.css`) – der Name steht im Tooltip und als `aria-label`. Die Entscheidungsknöpfe der Kartenvorschau („Als Set
  speichern“, „Verwerfen“) behalten Text neben dem Symbol. Neue Symbole kommen in `ICONS` in `ui-kit.js`, nicht in einzelne
  Seiten. Andere Dienst-Oberflächen (Adressbuch, Bibelverse) nutzen sie noch nicht.

- [fertig] Skripte: Datei mit unsichtbarem Zeichen im Namen war „kaputt“ (500 beim Öffnen). Der Name der Druckbogen-PDF enthielt
  eine unsichtbare Links-nach-rechts-Marke (U+200E, beim Kopieren/Speichern aus dem Browser entstanden); HTTP-Kopfzeilen sind
  Latin-1, `Content-Disposition: filename="…"` brach dabei mit `UnicodeEncodeError` ab. Jetzt `filename*=UTF-8''…` (RFC 5987)
  mit ASCII-Ersatzname, und beim Hochladen werden unsichtbare Formatzeichen (Unicode-Kategorie Cf) aus dem Namen entfernt.
  Lehre: jeder Dienst, der Dateinamen in Kopfzeilen schreibt, darf sie nie roh einsetzen.

- [fertig] Skripte: Vorschau in einem neuen Browser-Tab (Symbol „öffnen in neuem Tab“ neben dem Auge, `neuerTab()` in `ui.html`,
  `target=_blank`). PDF/Bild öffnen direkt `…/datei`, Pages die eingebettete `…/vorschau`, Word (.docx) eine eigene Seite
  `GET /api/skripte/{id}/ansicht` (`ansicht.html`, gleiche lokale `docx-preview`-Bibliothek wie die Inline-Vorschau, holt die
  Datei relativ über `datei`). Für das alte .doc gibt es den Knopf nicht.

- [fertig] Skripte: Umbenennen, Vorschau per Tipp auf den Namen, Aktionen im Drei-Punkte-Menü. Der Name der Datei ist jetzt
  selbst der Knopf für die Inline-Vorschau (an/aus); alles andere (neuer Tab, Text erkennen, Karten übernehmen, Umbenennen,
  Herunterladen, Löschen) liegt hinter dem Drei-Punkte-Symbol (`.uk-menu` im UI-Kit, schließt beim Klick daneben und mit
  Escape, immer nur eins offen). Umbenennen: `PUT /api/skripte/{id}` {dateiname}, `SkriptService.umbenennen` – die Endung
  bleibt automatisch erhalten (sie entscheidet über Anzeige und Auslesen), unsichtbare Zeichen und Schrägstriche werden
  entfernt, leerer Name abgelehnt; in der Oberfläche wird der Name zum Eingabefeld (Enter speichert, Escape bricht ab).
  Falle: `hidden` auf einem Element mit eigenem `display` (z. B. `.uk-menu-item`) wirkt nicht – dafür steht
  `.uk-menu-item[hidden] { display: none }` im UI-Kit.

- [fertig] Skripte: Hochladen über ein „+“ (statt dauerhaftem Datei-Feld oben). Das Plus klappt ein Formular auf: Ablagefläche
  zum Anklicken oder Hineinziehen (Drag & Drop), darunter der Name der Datei (vorbelegt mit dem Dateinamen ohne Endung, vor
  dem Hochladen änderbar), „Hochladen“ und „Abbrechen“. `POST /api/skripte` nimmt dafür ein optionales Formularfeld
  `dateiname` (`SkriptService.upload(..., wunschname=…)`, die Endung der Datei bleibt immer erhalten, gleiche Regel wie beim
  Umbenennen, gemeinsame Hilfe `_mit_endung`). Wieder die `hidden`-Falle: `.uk-upload[hidden]` braucht eigenes
  `display: none`, weil die Klasse `display: grid` setzt.

- [fertig] UI-Kit: Menüsymbol modernisiert. Das Drei-Punkte-Symbol ist jetzt waagerecht („…“), rund und ohne Rahmen
  (`.uk-icon-rund` in `ui-kit.css`), nur beim Darüberfahren erscheint ein runder Hintergrund. Dafür bekam `.uk-btn-ghost`
  generell keinen Browser-Rahmen mehr (vorher sah jeder Ghost-Knopf wie ein eckiges Kästchen aus) und einen Hover-Hintergrund.

- [fertig] UI-Kit mit fertigen Bausteinen (`kern/frontend/public/ui-kit.js` + `.css`): jeder Dienst nimmt sie von dort,
  statt sie in seiner `ui.html` neu zu bauen. Aus `skripte` herausgezogen und dort schon im Einsatz:
  `UIKit.menu([{ id, icon, text, onclick | href, danger, title }])` (Drei-Punkte-Menü, `.node` einfügen, `.punkt(id)` für
  einen einzelnen Eintrag; ein Menü offen, schließt beim Klick daneben/Escape/nach Auswahl),
  `UIKit.dropzone({ onFile, text, accept })` (Klick oder Drag & Drop, `.node`, `.zeigen(text)`),
  `UIKit.iconButton(name, beschriftung, { danger, primary, rund, onclick })`, `UIKit.icon(name)`/`setIcon(...)`.
  Neue Symbole in `ICONS`, neue Bausteine ebenfalls dort (nicht in einzelne Seiten). Regel: ein Baustein, den ein
  zweiter Dienst brauchen könnte, gehört ins UI-Kit.

- [fertig] Karteikarten bearbeiten: bisher ging nur Anlegen und Löschen. Neuer Anwendungsfall `FlashcardService.update_card`
  (Test zuerst) ändert Typ, Frage, Antwort/Optionen und Set einer Karte; Lernstufe und Fälligkeit bleiben (Bearbeiten ist
  kein Lernerfolg, wie bei Bibelversen). Geprüft wie beim Anlegen (`build_card`), eine abgelehnte Änderung lässt die Karte
  unverändert. `set_name=None` (Feld nicht mitgeschickt) lässt das Set, leerer Text nimmt die Karte aus dem Set
  (`PUT /api/karteikarten/decks/{deck}/cards/{id}`, `body.model_fields_set` unterscheidet „nicht angegeben“ von „leer“).
  Oberfläche: Stift-Knopf an jeder Karte im Karteikarten-Reiter (`DeckPanel.vue`), die Karte wird an Ort und Stelle zum
  Formular (dieselbe `CardForm.vue` wie beim Anlegen, mit `card`-Prop vorbefüllt, „Speichern“/„Abbrechen“), dazu ein
  Feld „Set (optional)“ auch beim Anlegen. Noch nicht in der Ansicht „Alle Karten“ (dort nur Löschen).

- [fertig] Skripte: weitere Dateitypen. Die Art einer Datei bestimmt eine Stelle, `skripte/app/domain/dateitypen.py` (Endung ->
  `art`, Content-Type, `kann_fragen`); `skript_out` liefert `art` und `kann_fragen`, die Oberfläche hat keine eigenen
  Endungs-Listen mehr. Neu: (1) **iPhone-Fotos (HEIC/HEIF)** werden beim Hochladen zu JPEG (`BildWandler`-Port, Pillow +
  pillow-heif, Drehung aus dem Foto übernommen), dazu **WEBP/GIF**; die Texterkennung wandelt jedes Bild vorher mit Pillow
  nach PNG (Tesseract liest nicht alle Formate). (2) **Audio** (mp3, m4a, aac, wav, ogg, flac) und **Video** (mp4, m4v, mov,
  webm) spielen direkt im Reiter (`<audio>`/`<video controls>`). Dafür kann `GET …/datei` jetzt HTTP **Range** (Antwort 206,
  `DateiSpeicher.lies_bereich` liest nur das Stück, höchstens 8 MB je Antwort) – Safari spielt Medien ohne das gar nicht ab.
  **Kern geändert** (Ausnahme zur Regel „Kern nie anfassen“, weil sonst Spulen über den Kern unmöglich ist): `forward()`
  reicht den `Range`-Header an den Dienst weiter und gibt `Accept-Ranges`/`Content-Range` samt Status 206 zurück (Rückgabe
  jetzt ein 4er-Tupel, alle anderen Antwort-Header gehen weiter verloren). (3) **Text/Markdown** (txt, md, in Latin-1 falls
  kein UTF-8; Listen- und Überschriftszeichen fallen bei Fragen weg) werden als reiner Text gezeigt und gelesen.
  (4) **OpenDocument (odt, odp) und PowerPoint (pptx)**: Text wird ausgelesen (`content.xml`, `ppt/slides/slideN.xml`), die
  Vorschau ist die reine Textansicht `GET …/text` (pptx mit „── Folie n ──“), kein Layout; Fragen/Karten gehen auch daraus.
  Weiter nur Download: altes `.doc` und alles Unbekannte. Nicht automatisch geprüft (kein Werkzeug da): echte
  .pptx-Datei und Video, nur mit nachgebauten Dateien/Tests.

- [fertig] Sets als eigene Ebene unter dem Fach (Fach > Set > Karten), Bearbeiten in beiden Karten-Ansichten. Ein Set ist ein
  Name: `Deck.sets` (angelegte Sets, auch leere, `.get("sets", [])` – kein Migrationsschritt) plus alle Namen, die auf Karten
  stehen (`Deck.set_namen()`, so erscheinen die früher aus Dateien übernommenen Sets von allein); `Card.set_name` bleibt das
  Feld an der Karte. Anwendungsfälle (Tests zuerst): `create_set`, `rename_set` (ändert alle Karten; ein Name, den es schon
  gibt, wird abgelehnt statt zwei Sets stillschweigend zusammenzuwerfen, Groß/Klein egal), `delete_set(mit_karten)` (Karten
  bleiben ohne Set oder werden mitgelöscht). `add_card`/`update_card` ordnen eine Karte einem vorhandenen Set auch bei anderer
  Schreibweise zu, ein neuer Name legt das Set an. Routen: `POST/PUT/DELETE /api/karteikarten/decks/{id}/sets` (beim Löschen
  steht der Name als Abfrage-Parameter, nicht im Pfad, weil er jedes Zeichen enthalten darf); `deck_out` liefert `sets`
  (Name, Karten, fällige). Oberfläche: im Fach-Reiter Karteikarten eine Chip-Leiste (Alle · jedes Set mit Anzahl · Ohne Set ·
  „+ Set“), das gewählte Set zeigt Name, Umbenennen (Stift) und „Set löschen“ (Karten behalten oder mitlöschen); „+ Neue Karte“
  wählt das gerade offene Set vor, im Karten-Formular (Neu und Bearbeiten, `CardForm.vue`) gibt es eine Set-Auswahl mit
  „Kein Set“ und „+ Neues Set …“. „Alle Karten“ (oberer Reiter, `CardsView.vue`) kann jetzt ebenfalls Karten bearbeiten und nach
  Set filtern. Beide Ansichten nutzen dieselbe `CardForm.vue`/`CardItem.vue` (kein zweiter Bearbeiten-Code).

- [fertig] Skripte: bessere Texterkennung, Textqualität, Volltextsuche. (1) `ocrmypdf` läuft jetzt mit `--deskew --rotate-pages
  --optimize 2` (schiefe/gedrehte Scans werden vorher geradegezogen, Seitenbilder per `pngquant` verkleinert – am 149-MB-Skript
  etwa 60 % kleiner) und mit den genauen Sprachdaten `tessdata_best` für Deutsch (Dockerfile lädt sie beim Bauen einmal von
  GitHub, danach läuft alles ohne Internet). „Text neu erkennen“ im Menü (`POST …/text-erkennen?neu=true`): die alte
  Textfassung bleibt gültig, bis die neue fertig ist. `text_groesse` zeigt die Größe der Textfassung. (2) **Textqualität**
  (`GET …/qualitaet`, Menü „Textqualität prüfen“): `domain/qualitaet.py` schätzt je Seite ohne Wörterbuch, wie viele Zeichen in
  glaubhaften Wörtern stehen (Vokalanteil, Konsonantenketten, Groß/Klein mitten im Wort, Sonderzeichen-Müll); Seiten unter 85
  gelten als „unsicher“ und werden als Links zur Seite gezeigt. Eine Schätzung, kein Beweis: das gut erkannte Skript liegt
  zwischen 89 und 100 (Median 98), die Rauschzeilen aus Logos/Randnotizen fallen auf Seitenebene kaum ins Gewicht.
  Nachgemessen an einer Seite mit Tabelle: ohne `--oversample 300` fehlten Tabellenzeilen (z. B. „Pfingstpredigt“), mit 300 dpi
  Hochrechnung der Scans wurden sie erkannt – darum steht `--oversample 300` dabei (Erkennung dauert länger, ein 135-Seiten-
  Skript rund eine Stunde im Hintergrund). Die Schätzung der Textqualität (`qualitaet`) merkt solche fehlenden Zeilen nicht,
  sie bewertet nur den vorhandenen Text. (3) **Volltextsuche** (`GET /api/skripte/suche?subject_id=&q=`, Suchfeld über der Liste): alle Wörter müssen auf derselben
  Seite stehen, Teilwörter zählen, Groß/Klein egal, Silbentrennung am Zeilenende wird zusammengezogen (`domain/suche.py`).
  Treffer mit Datei, Seite und Ausschnitt; Klick öffnet die Datei an der Seite (`#page=N&search=…`). Durchsucht werden PDF
  (mit Text oder erkannter Textfassung), Pages, Word, Text/Markdown, odt/odp/pptx (je Folie); gescannte PDFs ohne erkannten Text
  werden als „nicht durchsucht“ gemeldet. Die Seitentexte merkt sich der Dienst als `<id>.seiten` (JSON, mit Quelle und Größe;
  ändert sich die Quelle oder wird neu erkannt, wird neu gelesen), damit ein 150-MB-Skript nicht bei jeder Suche neu gelesen wird.
  Alles läuft lokal im Container (ocrmypdf, Tesseract, pngquant, pypdf), nichts geht ins Internet.

- [fertig] Aufgaben-Standard (erster Schritt der Verfeinerung der Aufgaben, bleibt im Kern): jede Aufgabe hat eine **Art**
  (`ARTEN` in `domain/models.py`: allgemein, klausur, ausarbeitung; fragen, lesen_pflicht, lesen_skript, lesen_bibel sind schon
  erlaubt und folgen mit eigenen Funktionen), **`zaehlt`** (aus = „nur zum Lernen“, zählt nicht zum Gesamtfortschritt), Notiz und
  für die Ausarbeitung **Soll/Ist/Einheit** (Seiten, Wörter, Einträge). `Aufgabe.fortschritt()` gibt 0–100 (erledigt = 100,
  sonst Ist gegen Soll); `_aufgaben_part` rechnet damit gewichtet (Gewichtung wie bisher: fehlt sie überall, zählt jede
  Aufgabe gleich viel; sind alle „nur zum Lernen“, gibt es keinen Aufgaben-Fortschritt). Alles optional und mit
  `.get(..., Standard)` gelesen: alte Aufgaben laufen unverändert als „allgemein“. **Bearbeiten**: `PATCH /api/subjects/{id}/
  aufgaben/{aufgabe_id}` (`SubjectService.update_aufgabe`, nur mitgeschickte Felder ändern sich, `null`/leer entfernt Frist,
  Gewichtung, Umfang; abgelehnte Änderung lässt die Aufgabe unverändert; dieselben Prüfregeln wie beim Anlegen in
  `_pruefe_aufgabe`); das alte `PUT …/aufgaben/{id}` (erledigt umschalten) bleibt. Der Fach-Status „Nur Klausur fehlt“ hängt an
  der Art `klausur` (der Titel „Klausur“ gilt für alte Aufgaben weiter). Oberfläche: ein Formular für alle Arten
  (`AufgabeForm.vue`, Art als Auswahlkacheln, zeigt je Art die passenden Felder; Frist heißt je Art Frist/Termin/Abgabe,
  `AUFGABEN_ARTEN` in `domain/status.js`), Stift-Knopf an jeder Aufgabe (Bearbeiten an Ort und Stelle), Anzeige mit Art-Marke,
  „in 12 Tagen“ bis zum Termin, Balken Ist/Soll, „nur zum Lernen“-Marke; die Übersicht zeigt dasselbe. Noch offen (nächste
  Schritte, siehe Verfeinerung): Orientierungsfragen mit automatischem Karteikarten-Set, Lesepensen Pflicht/Skript/Bibel mit
  Fortschritt aus dem Lesenachweis, Pflichtlektüre-Formular ans Fach knüpfen, Gesamtfortschritt nur aus gewichteten Aufgaben.
  Entschieden (Nutzer: „Von allem“): der Gesamtfortschritt bleibt das Mittel aus ALLEM – dem Aufgaben-Teil und jedem Dienst, der
  einen Fortschritt meldet (Lesen, Karteikarten, …). Er entsteht nicht nur aus den Aufgaben. Dass ein Lesepensum oder ein
  Karteikarten-Set einmal als eigener Teil und einmal über die verknüpfte Aufgabe zählt, ist damit gewollt.

- [fertig] Aufgabe „Orientierungsfragen“ (Art `fragen`, Schritt 2 der Aufgaben-Verfeinerung): die Fragen werden beim Anlegen
  automatisch zu einem **Karteikarten-Set** dieses Fachs, die Aufgabe merkt sich nur dessen Namen (`Aufgabe.set_name`, Kern
  kennt keine Karten). Quelle im Formular (`AufgabeForm.vue`): Fragen eintippen/einfügen (eine je Zeile, Nummern/Aufzählungs-
  zeichen vorne fallen weg) oder eine Datei im Fach (Reiter „Skripte“: Fragenliste, Druckbogen mit Antworten, über
  `GET /api/skripte/{id}/karten`, die Antworten kommen mit, wenn die Datei sie hat). Reine Frontend-Orchestrierung: Set anlegen
  (gibt es den Namen schon, wird das Set weiterverwendet), Karten anlegen (schon vorhandene Fragen im Fach werden übersprungen,
  fehlende Antwort = „(Antwort noch nicht eingetragen)“), den Reiter „Karteikarten“ im Fach einblenden, dann die Aufgabe speichern.
  Set-Name folgt dem Titel, solange man ihn nicht selbst ändert. **Fortschritt** der Aufgabe = Anteil sicher gelernter Karten
  (Stufe 4+) im Set: der Karteikarten-Dienst liefert in `deck_status` jetzt `sets` (Name, Karten, `mastered`), der Kern liest das
  aus dem Status, den er ohnehin abfragt (`SubjectService._set_staende`), und gibt es an `Aufgabe.fortschritt(extern)` – kein
  neuer Dienst-Aufruf. `deck_out.sets` hat zusätzlich `mastered_count` für die Anzeige im Reiter „Aufgaben“ („1 von 3 Karten
  sicher gelernt · 33 %“ mit Balken). Beim Bearbeiten lässt sich das Set aus den vorhandenen Sets wählen. Hinweis: Karteikarten
  zählen damit zusätzlich zur eigenen Karteikarten-Kachel in den Gesamtfortschritt – gewollt (Entscheidung „Gesamtfortschritt =
  Mittel aus allem“, siehe Aufgaben-Standard).

- [fertig] Lese-Aufgaben (Arten `lesen_pflicht`, `lesen_skript`, `lesen_bibel`, Schritt 3 der Aufgaben-Verfeinerung): die Aufgabe
  legt beim Anlegen gleich das passende Pensum im Lesenachweis an und merkt sich dessen Id (`pensum_id`, jetzt auch beim
  Anlegen mitgebbar). Reine Frontend-Orchestrierung in `AufgabeForm.vue`: **Pflichtlektüre** = Bücher mit Titel und Seitenzahl
  (Summe als Umfang), Start/Frist, Durchgänge; **Skript** = Datei aus dem Reiter „Skripte“ wählen (die Seitenzahl kommt aus
  `GET …/qualitaet.seiten_gesamt`, lässt sich überschreiben, auch ohne Datei von Hand) – nur Lesefortschritt mit Seitenzahl;
  **Bibel** = Bücher der Bibel als Auswahl-Chips (Altes/Neues Testament mit einem Klick, Kapitelzahl aus dem Bibel-Dienst
  `kapitel_gesamt`), Einheit Kapitel, Durchgänge. **Fortschritt**: der Lesenachweis meldet je Pensum `percent` im Status
  (`subject_status.pensen`), der Kern gibt das über `SubjectService._set_staende` an `Aufgabe.fortschritt(extern)` – jede mit
  einem Pensum verknüpfte Aufgabe (auch alte, von Hand verknüpfte) zählt jetzt mit ihrem echten Lesestand in den
  Gesamtfortschritt statt nur mit einem Haken. Gewichtung wie überall: mit Gewichtung zählt die Aufgabe entsprechend, ohne nur
  gleich viel, solange keine andere Aufgabe eine hat (Test: Pflichtlektüre zu 50 % gelesen, mit 30 % Gewichtung hob den
  Aufgaben-Fortschritt von 39 auf 41). **Formular** der Pflichtlektüre (`Aufgabe.formular`): `standard` (Vorlage „Lesenachweis
  Pflichtlektüre“ – Knopf „Formular als PDF“ in der Aufgabe füllt sie mit den tatsächlich gelesenen Seiten und Name/Gemeinde aus
  dem Profil), `angefragt` (Marke „Formular angefragt“; das erhaltene Formular lässt sich aus den Dateien im Reiter „Skripte“
  verknüpfen → `skript:<Datei-Id>`, Link öffnet es) oder leer. Bei einem fremden Formular füllt die App nichts aus (die
  Feldpositionen müssten von Hand eingemessen werden, siehe `pdfcreator`). Bücher/Seiten/Durchgänge eines angelegten Pensums
  ändert man weiter im Reiter „Lesenachweis“.

- [fertig] Aufgaben neu gestaltet und nachträglich verknüpfbar (Nutzer: „Design sehr schlecht“, „kann nichts verknüpfen“).
  **Design**: `AufgabeKachel.vue` statt der langen Zeile im `AufgabenPanel.vue`: oben Haken, Titel und Drei-Punkte-Menü
  (`MenuButton.vue`: Bearbeiten, Verknüpfungen, Löschen), darunter eine Angaben-Zeile (Art, Termin mit „in N Tagen“, Gewichtung,
  „nur zum Lernen“), ein schmaler Fortschrittsbalken mit Text (Quelle: Lesepensum, Karteikarten-Set oder Ist/Soll) und kleine
  Marken für das, was verknüpft ist. Ursache der zerfallenen Anordnung bei mittlerer Breite: `.panel` ist `flex-col`, ein
  zusätzliches `flex items-center` zentrierte alles untereinander – Kacheln brauchen eine eigene Zeile innen drin. **Verknüpfen
  nachträglich** (Menü „Verknüpfungen“, bleibt offen): Lesepensum, Karteikarten-Set (jede Aufgabe, nicht nur Orientierungsfragen –
  `_set_staende` nimmt jede Aufgabe mit `set_name`), Skript zum Pensum, bei der Pflichtlektüre das Formular (Standard / angefragt /
  erhaltene Datei). **Skript am Pensum**: `ReadingTask.skript_id` (nur die Id, `PUT /api/lesenachweis/tasks/{id}/skript`,
  `.get(..., None)`), sichtbar als Marke in der Aufgabe und als Link mit Auswahl auf der Pensum-Kachel im Reiter Lesenachweis; ein
  beim Anlegen einer Skript-Lese-Aufgabe gewähltes Skript wird gleich am Pensum hinterlegt. **Fehler behoben**: beim Ändern einzelner
  Angaben schickte `subjectService.updateAufgabe` alle Felder mit leeren Werten mit (leerer Titel) – der Kern lehnte das ab, die
  Verknüpfung schlug still fehl; jetzt gehen nur die genannten Felder raus (`teilFelder`). Lehre: Teil-Änderungen nie über die
  Anlege-Aufbereitung schicken.

- [fertig] Sammelrunde (Nutzer: „mache soviel wie möglich auf einmal“):
  **Texterkennung in Stücken**: `OcrmypdfTexterkennung` teilt ein Skript in Stücke zu 20 Seiten (`STUECK_SEITEN`), erkennt jedes
  einzeln (3 Seiten gleichzeitig) und fügt sie mit pypdf wieder zusammen – der Speicherverbrauch hängt nicht mehr von der Dicke des
  Skripts ab (ein ganzes 135-Seiten-Skript mit 300 dpi wurde von Docker bei 7,6 GB wegen Speichermangels beendet), und ein Fehler
  trifft nur ein Stück. Tests mit untergeschobener Erkennung (Reihenfolge, Stückelung, Fehler). **Set-Verwaltung in „Alle
  Karten“**: die Chip-Leiste samt Anlegen/Umbenennen/Löschen steht jetzt als `SetLeiste.vue` bereit und wird vom Fach-Reiter UND
  von „Alle Karten“ (sobald ein Fach gewählt ist) benutzt – eine Stelle statt zwei. **Lesepensum in der Aufgabe bearbeiten**
  (`AufgabeForm.vue`, nur Bearbeiten): Start, Durchgänge, Bücher/Seiten des verknüpften Pensums, die Frist ist die der Aufgabe.
  Dabei Fehler im Lesenachweis behoben: beim Bearbeiten bekamen alle Bücher neue Ids, Leseeinträge verloren ihr Buch;
  `ReadingService._validate_task` behält jetzt die Id (über die mitgeschickte `id`, sonst über den Titel), `BuchIn.id`, die
  Oberfläche schickt sie mit (Test `test_buecher_beim_bearbeiten_behalten_ihre_id…`). Fehler gefunden beim Bau: `pensumLaden()` lief
  im Setup vor der Definition von `info` (TDZ, still verschluckt) – jetzt in `onMounted`. **Bibelverse und Adressbuch** nutzen das
  Drei-Punkte-Menü des UI-Kits (`UIKit.menu`) für Bearbeiten/Löschen/Entfernen. **Schmale Breite** geprüft (375 px): Kopfzeilen
  der Aufgaben-, Karten- und Lesenachweis-Reiter umbrechen (`flex-wrap`), kein seitliches Scrollen mehr. **Proxmox**:
  `deploy/proxmox/` (README mit VM-Größe – 8 GB RAM wegen der Texterkennung –, `Caddyfile` für HTTPS, Compose-Zusatz mit Caddy
  statt Port 8170); die Compose-Datei ist mit `docker compose config` auf Gültigkeit geprüft, auf einer echten Proxmox nicht probiert.
  Weiter offen: Ausfüllen fremder Formulare (Feldpositionen von Hand), Test mit echter PowerPoint-/Videodatei, Prüfung auf dem iPad.

- [fertig] Bibel-Verstext deutlich genauer, dazu Fraktur-Texterkennung für gescannte, alte Bibelausgaben
  (auf Wunsch, „fehlerfrei“ als Ziel und „auch gotische Texte erkennen“):
  - **`PyMuPdfVerseExtractor` ersetzt `PypdfVerseExtractor`** (`verse_extractor.py`): liest nicht mehr nur
    rohen Fließtext mit Regel-Erkennung, sondern über PyMuPDF (`pymupdf`) je Textabschnitt Schriftart UND
    -größe – die Schlachter-PDF nutzt das sehr konsequent (Fließtext `*-Regular`, Verszahl direkt davor FETT
    und etwas kleiner, Fußnotenzeichen/-text deutlich kleiner, Zwischenüberschriften kursiv, Buchtitel
    deutlich größer). Damit fallen jetzt zuverlässig weg: ganze Fußnoten-Absätze, die bei der alten
    Zeilen-Erkennung mitten in einen Vers hineinrutschten (z. B. komplette Fußnoten-Fundgrube in Joh 1,29),
    einzelne Fußnotenzeichen mitten im Wort (z. B. „Weltb“ → „Welt“), Zwischenüberschriften samt
    Bibelstellen-Zeile darunter (auch zweizeilige mit einer Art Augenbraue, z. B. „Jesus und Nikodemus.“ +
    „Die Notwendigkeit der Wiedergeburt“) und der Buchtitel am Buchanfang.
  - **Kapitelgrenze genauer**: jede verworfene Zwischenüberschrift ist ein Kandidat für die exakte Stelle, an
    der das unnummerierte Vers 1 eines Kapitels beginnt – erst bestätigt, wenn danach tatsächlich eine
    Verszahl kommt, die kleiner ist als die zuletzt gesehene (sonst wäre z. B. „Die erste Tempelreinigung“
    mitten in Johannes 2, weit vor dessen Ende, fälschlich als Kapitelgrenze genommen worden – nur die ihr
    unmittelbar vorausgehende Überschrift vor einer echten Rücksetzung zählt). Ohne eine passende Überschrift
    bleibt die alte, bekannte Lücke (Vers 1 hängt am Ende des letzten Verses des vorigen Kapitels).
  - **Der Gottesname „HERR“** steht in dieser Ausgabe in Kapitälchen (großes „H“ + kleines „ERR“/„ERRN“, in
    derselben Schriftgröße wie ein Fußnotenzeichen, auch in kursiven Psalm-Überschriften) – ohne Gegenmaßnahme
    wäre er durchgehend zu „H“ verstümmelt worden. Unterschieden wird über die Länge (ein Fußnotenzeichen ist
    immer genau EIN Zeichen) und darüber, ob die Zeile daneben noch normal großen Fließtext hat.
  - **Bekannte, nicht behobene Fälle** (ehrlich dokumentiert, keine redaktionell geprüfte Ausgabe): Psalmen
    numerieren die Überschrift selbst als Vers 1 (anders als der Rest der Bibel) – ein einmaliger
    Inhalts-Überlapp zwischen Hiob-Ende und Psalmen-Anfang (die Startseite der Psalmen trägt im Druck noch
    das Ende von Hiob) verschiebt dadurch die Kapitelzählung der Psalmen durchgehend um 2 (z. B. steht unter
    „Kapitel 23“ der Text von Psalm 21) – eine Folge der Seiten-genauen (nicht zeilen-genauen) Buchgrenzen, die
    schon vor dieser Änderung so bestanden; ein großer Kapitälchen-Titel wie „DIE URZEIT: VON DER SCHÖPFUNG
    BIS ABRAHAM“ am Anfang von 1. Mose hängt am ersten Vers (dieselbe Kapitälchen-Schrift wie bei „HERR“, nur
    als ganze Zeile statt eines einzelnen Worts, kein allgemein sicherer Weg, beides zu unterscheiden); nach
    dem letzten Buch (Offenbarung) laufen die Seiten des Anhangs (Landkarten, Maßangaben) ungebremst als
    weitere, nicht existierende Kapitel mit – es gibt kein nächstes Buch, das die Seite begrenzt. Insgesamt
    jetzt rund 31 100 statt vorher rund 25 000 gefundene Verse (von geschätzt gut 31 100 insgesamt).
  - Umfangreiche neue Tests (`tests/test_verse_extractor.py`, mit `reportlab` nachgebaute Seiten mit genau
    kontrollierten Schriftarten/-größen) decken alle diese Fälle einzeln ab, dazu die Rückfallebene unten.
  - **Fraktur-Texterkennung** (`fraktur_ocr.py`, `OcrmypdfFrakturTexterkennung`): erkennt beim Hochladen
    automatisch (`noetig()`, prüft die ersten Seiten auf vorhandenen Text), ob die Datei noch keine eigene
    Textebene hat (ein gescanntes, in Fraktur gesetztes Faksimile, z. B. eine alte Luther-Ausgabe) und legt in
    dem Fall zuerst per `ocrmypdf`/Tesseract eine unsichtbare Textebene darüber (wie beim Skripte-Dienst,
    `--deskew --rotate-pages --oversample 300 --optimize 2`, in Stücken zu 20 Seiten erkannt, damit der
    Speicherverbrauch nicht von der Seitenzahl einer ganzen Bibel abhängt), bevor die normale Seiten-/
    Vers-Erkennung überhaupt ansetzen kann – dafür `BibelService.hochladen` jetzt zweigeteilt: die
    Seiten-Erkennung läuft nur, wenn schon Text da ist, sonst holt `nach_dem_hochladen_im_hintergrund`
    (ersetzt den bisherigen alleinigen Aufruf von `verse_im_hintergrund_einlesen` im Adapter) erst die
    Texterkennung, dann die Seiten-, dann die Vers-Erkennung in einem Rutsch nach. Sprachdaten aus
    `tessdata_best` (Dockerfile): `deu_latf` (eigens für deutschen Fraktur-Text), `Fraktur` (das allgemeinere
    Skript-Modell) und `deu` (moderne Vor-/Titelseiten, Antiqua-Fußnoten) kombiniert (`-l deu_latf+Fraktur+deu`).
    Erkennt eine solche OCR-Textebene naturgemäß keine Schriftart-Unterschiede mehr (jedes Zeichen gleich
    gewichtet) – `PyMuPdfVerseExtractor` fällt dort automatisch auf die alte, reine Textregel zurück (Zahl am
    Zeilenanfang/nach Satzzeichen, siehe `_regelbasierte_marken`), dieselbe (ungefähre) Güte wie vor dieser
    Umstellung. Ersetzt NICHT die aktuell hinterlegte Bibel, sondern nur den nächsten Upload – eine zweite,
    gleichzeitig verfügbare Ausgabe (modern UND Faksimile nebeneinander) wäre eine größere, eigene Erweiterung
    (mehrere Editionen statt einer einzigen Datei) und ist hier bewusst nicht mit angefasst.
    Gegen eine synthetische, textlose PDF geprüft (`tests/test_fraktur_ocr.py`, `noetig()`- und
    Stückelungs-Tests wie beim Skripte-Dienst); eine echte alte Fraktur-Faksimile-Datei lag nicht vor, die
    OCR-Qualität selbst ist darum nicht an echtem Material geprüft.

- [fertig, Grundgerüst] Neuer Dienst `kommentare`: Bibelkommentare aus gemeinfreien Quellen (Werken), je
  Versbereich einer Stelle. Fachübergreifend wie glossar/predigten (`./neuer-dienst.sh kommentare
  "Kommentare"`, eigene Kopie von `domain/bible.py`), nutzt denselben Verweis-Mechanismus wie glossar
  (`HttpBibelVerweise`, `art="kommentare"`, `BIBEL_URL`) – jeder Eintrag legt beim ersten Vers seines Bereichs
  einen Verweis beim Bibel-Dienst an, best effort wie überall (ein kurz nicht erreichbarer Bibel-Dienst
  verhindert das Anlegen nicht).
  - **Datenmodell**: `Quelle` (Titel, Autor, Sprache, Lizenz, Quell-URL, Namensnennung – eigene JSON-Datei
    `quellen.json`) und `KommentarEintrag` (Quelle, Buch, Kapitel, `vers_von`/`vers_bis`, Text, Verweis-ID –
    `eintraege.json`). `EintraegeRepository.zu_stelle(buch, kapitel, vers)` findet alle Einträge, deren Bereich
    diesen Vers einschließt (`vers_von <= vers <= vers_bis`), unabhängig von der Quelle.
  - **API**: `GET/POST /api/kommentare/quellen`, `DELETE /api/kommentare/quellen/{id}` (löscht auch alle ihre
    Einträge samt Verweisen), `GET /api/kommentare/quellen/{id}/eintraege`, `GET /api/kommentare/eintraege?
    buch=&kapitel=&vers=` (quellenübergreifend, mit `quelle_titel`/`quelle_sprache` je Treffer),
    `POST/DELETE /api/kommentare/eintraege`. `KommentarService.import_ersetzen(quelle_id, eintraege)` ersetzt
    alle Einträge einer Quelle auf einmal (für einen Importer) – ein einzelner ungültiger Eintrag (z. B. ein
    nicht erkanntes Buch beim Parsen) bricht den ganzen Import nicht ab, nur dieser eine wird übersprungen.
  - **Oberfläche**: neuer globaler Reiter „Kommentare" (`KommentareView.vue`, Symbol `kommentare`) – Quellen
    als Chips, je Quelle Verwaltung (anlegen/löschen) und ihre Einträge (anlegen/löschen). ZUSÄTZLICH direkt im
    „Lesen"-Bereich von `BibelView.vue`: jede Verszahl ist jetzt anklickbar (`versWaehlen`), darunter erscheint
    ein Kommentare-Panel mit allen Treffern quellenübergreifend (Quelle + Bereich + Text je Treffer, mit
    Sprachmarke `(en)` bei nicht-deutschen Quellen) – beide Darstellungen auf Wunsch nebeneinander, nicht nur eine.
  - **Matthew Henry importiert** (auf Wunsch zuerst, vor Dächsel/Schlatter): statt HTML von CCEL zu
    scrapen oder ein SWORD-Modul selbst zu entpacken, liefert die kostenlose, quellenoffene **HelloAO Bible
    API** (`bible.helloao.org`, keine Anmeldung/kein Schlüssel nötig) Matthew Henrys „Commentary on the Whole
    Bible" fertig als sauberes JSON, einmal je Kapitel (`GET /api/c/matthew-henry/{USFM}/{Kapitel}.json`) –
    kein eigenes Parsen von HTML oder Binärformat nötig, keine OCR-Fehler (anders als bei der unten erwähnten
    Dächsel-Quelle). `matthew_henry.py`: `_USFM`, eine feste Zuordnungstabelle der 66 Bücher zu den üblichen
    USFM-Dreibuchstaben-Codes (z. B. `JHN`, `ROM`) in derselben Reihenfolge wie `BOOKS`, gegen die Buchliste
    geprüft; `HelloAoKlient.kapitel()` liefert `None` bei 404 (kein Henry-Kommentar zu diesem Kapitel – Henry
    deckt insgesamt nur rund 4100 von gut 31000 Versen ab, kommentiert oft mehrere Verse unter einer
    Überschrift zusammen statt jeden einzeln). Ein JSON-Eintrag mit `number=n` deckt darum alle Verse bis
    AUSSCHLIESSLICH zum nächsten Eintrag im selben Kapitel ab; der letzte Eintrag eines Kapitels deckt
    vorsichtshalber nur seinen eigenen Vers (die wirkliche letzte Versnummer des Kapitels ist von der
    API-Antwort aus nicht bekannt).
    Route `POST /api/kommentare/import/matthew-henry` (Body optional `{"buecher": ["Mt", "Mk"]}`, leer/fehlend
    = die ganze Bibel) startet den Import im Hintergrund (202, wie bei der Bibel-Texterkennung) – legt beim
    ersten Aufruf die Quelle „Matthew Henry, Commentary on the Whole Bible" an (gemeinfrei, CC Public Domain
    Mark, `sprache="en"`). Dafür neuer Anwendungsfall `KommentarService.import_teilweise`: ersetzt anders als
    `import_ersetzen` nur die Bücher, die in den neuen Daten tatsächlich vorkommen – ein Import in mehreren
    Schritten (z. B. erst ein Buch zum Prüfen, später der Rest, oder ein erneuter Lauf für nur ein Buch)
    löscht nicht versehentlich die Einträge anderer, schon importierter Bücher derselben Quelle.
    Gegen die echte API geprüft: voller Import aller 66 Bücher (rund 1167 Kapitel-Aufrufe, mit 0,15 s Pause
    je Aufruf aus Rücksicht auf die kostenlose API) ergab 4123 Einträge (ein einzelner mit unplausiblem
    Versbereich wurde übersprungen, siehe `_eintraege_aus_roh`) – nahe an den von der API selbst gemeldeten
    rund 4124. Stichproben (Joh 3,16; Ps 23,1; 1Mo 1,1; Röm 8,28) inhaltlich passend.
  - **Noch offen**: Dächsel (sermon-online.com, gemeinfrei) und Schlatter (teils Fraktur-Scans, 1913) als
    weitere, deutschsprachige Quellen. Für Dächsel liegt schon eine Analyse vor: die von sermon-online.com
    mitgelieferte TXT-Fassung ist eine OCR-Erkennung des alten Drucks mit deutlich sichtbaren Fehlern (z. B.
    Ziffern als Buchstaben gelesen – „Z." statt „3."), UND Dächsel fügt die Auslegung in eckigen Klammern
    MITTEN in den Bibelvers ein (kein sauber abtrennbarer Auslegungstext wie bei Matthew Henry) – beides macht
    einen automatischen Import hier deutlich unsicherer; noch nicht begonnen.

## Fach-Vertrag (jeder Dienst)
`GET /api/health` · `PUT /api/subjects/{id}` {name} · `DELETE /api/subjects/{id}` · `GET /api/subjects/{id}/status` (darf `progress` 0 bis 100 oder null enthalten) ·
`GET /api/manifest` {name,label,panel,status:[{key,label}]} · optional `GET /api/subjects` (vorhandene Fächer, der Kern übernimmt sie).
Der Kern ruft ihn auf; die Fach-ID ist das Einzige, was Dienste teilen.

## Später
Aus der Bibelstudium-Mindmap (siehe Artefakt, von Claude am 2026-10-19 aus einer Skizze gebaut) abgeleitete
Arbeitspakete. Jedes ist ein eigener Dienst oder eine klar abgegrenzte Erweiterung eines bestehenden – damit
auf einem eigenen Branch/Worktree unabhängig von den anderen bearbeitbar, mehrere parallel in getrennten
Chats/Sitzungen. Bibel ist dabei schon jetzt die Grundlage für alles (siehe Entscheidungen: „Bibel als
Grundlage“) – kein Paket muss darauf warten, dass das erst gebaut wird.

- **A – Kommentare & Verbindungen** (neuer Dienst `notizen`, nutzt den vorbereiteten Verweis-Mechanismus des
  Bibel-Dienstes): eigene Gedanken an einer Bibelstelle; jeder Kommentar legt einen Verweis (`art="kommentar"`)
  im Bibel-Dienst an, „was verweist hierher?“ zeigt dann Register-Einträge und Kommentare zusammen.

- **A – Kommentare & Verbindungen** [fertig, siehe Stand] (neuer Dienst `notizen`, nutzt den vorbereiteten
  Verweis-Mechanismus des Bibel-Dienstes): eigene Gedanken an einer Bibelstelle; jeder Kommentar legt einen
  Verweis (`art="kommentar"`) im Bibel-Dienst an. Offen für später: „was verweist hierher?“ zeigt noch keine
  Register-Einträge und Kommentare zusammen an einer Stelle (der Bibel-Dienst kennt den Verweis schon, nur
  keine Oberfläche dafür).
- **B – Konkordanz & Stichwortsuche** (Erweiterung Bibel-Dienst): `GET /api/bibel/suche?wort=…` durchsucht
  den schon eingelesenen Verstext aller Bücher, liefert Fundstellen – Grundlage auch für Paket D.
- **C – Orte mit Landkarte** (Erweiterung Register-Dienst): Koordinaten je Ortseintrag (von Hand oder
  Geocoding-Vorschlag), Kartenansicht im Register-Reiter.

- **B – Konkordanz & Stichwortsuche** (Erweiterung Bibel-Dienst): `GET /api/bibel/suche?wort=…` durchsucht
  den schon eingelesenen Verstext aller Bücher, liefert Fundstellen – Grundlage auch für Paket D.
- **D – Fragen & KI** (neuer Dienst `fragenki`, wie `aufgabenleser`: Ollama liefert nur einen Vorschlag):
  Fragen zu einem Kapitel generieren, als Karteikarte übernehmbar; Lernstand-Statistik separat (fachübergreifend).
- **E – Predigt-/Schreibarchiv** (neuer Dienst `predigten`, wie `bibliothek`: Upload + Texterkennung):
  Predigten/eigene Texte hochladen, optional mit Verweis auf die behandelte Bibelstelle (Mechanismus wie A).
- **F – Griechisches Glossar** (neuer Dienst `glossar`, fachübergreifend wie `bibel`, nutzt denselben
  Verweis-Mechanismus wie A): ein Eintrag hält griechisches Wort, Transliteration und Erklärung; beliebig
  viele Bibelstellen je Wort, jede legt einen Verweis (`art="glossar"`) beim Bibel-Dienst an. Oberfläche:
  neuer globaler Reiter „Glossar“, alphabetische Liste mit Suchfeld, Bibelstellen als anklickbare Chips
  (wie im Register). Kein eigener griechischer Grundtext nötig (das wäre ein viel größerer, vager Brocken –
  eine eigene Textquelle parallel zum deutschen Vers einzubinden) – diese kleinere, konkrete Form schlägt das.
- **G – Gliederung & Spickzettel, wissenschaftliche Zitierhilfe** (Erweiterung des `notizen`-Diensts aus A):
  strukturierte Gliederungspunkte statt freier Kommentare, Export mit Quellenangabe. Baut auf A auf.
- **H – Automatische Fortschritt-Vorschläge** (Kern-Erweiterung, Ausnahme „Aufgaben liegen im Kern“ gilt
  weiter): baut auf D auf, braucht also die KI-Anbindung zuerst.

A, B, D, E, F sind voneinander unabhängig und direkt startbar (C ist fertig, siehe Stand).
G hängt an A, H an D.

Ältere, von der Mindmap unabhängige Ideen: Priorisierung (Eisenhower: dringend/wichtig) als eigener Dienst für
Aufgaben · Kalender-Dienst (Aufgabe, Soll, Ist) · Bulk-Import der 50 Fächer aus dem Studienablaufplan (SE,
Dozent, Semester; Foto kann Lesefehler enthalten – Kontrollliste nötig) · Fristen-Erinnerung über alle Fächer.

## Entscheidungen
- **Bibel als Grundlage** (auf Wunsch festgehalten): der Bibel-Dienst ist die einzige Quelle für Bibeltext.
  Ein Dienst, der Verstext braucht, holt ihn über die öffentliche API des Bibel-Diensts (direkter
  Dienst-zu-Dienst-Aufruf im Docker-Netz, `BIBEL_URL`, wie bei `schnelllesen` → `HttpBibelQuelle`), legt sich
  nie eine eigene Kopie des Textes an. Zeigt ein Dienst auf eine einzelne Bibelstelle (ein Kommentar, ein
  Register-Eintrag, eine Predigt), meldet er das als `Verweis` beim Bibel-Dienst an (`POST /api/bibel/verweise`,
  siehe dessen generischer Verweis-Mechanismus) – so bleibt „was verweist hierher?“ an einer Stelle beantwortbar,
  über alle Dienste hinweg. Nur die Buchliste/der Parser (`domain/bible.py`) bleibt pro Dienst eine eigene
  Kopie (siehe unten), der Text selbst nie.
- Der Kern ist der einzige Eingang der Oberfläche; er reicht Aufrufe an die Dienste weiter.
- Tempo für die Prognose: Durchschnitt der letzten 14 Tage. „Knapp“ = Tempo unter 115 % des Bedarfs.
- Bibelbücher: 66, evangelische Reihenfolge, Kurznamen nach Lutherbibel; Bücher mit einem Kapitel (Obd, Phlm, 2Joh, 3Joh, Jud): „Jud 5“ = Vers 5.
  Jeder Dienst, der Bibelstellen kennt (Register, `bibel`), hat eine eigene Kopie der Buchliste/des Parsers (`domain/bible.py`) –
  Dienste teilen keinen Code, nur die Fach-ID (siehe Regeln); Kurznamen und Reihenfolge bewusst überall identisch gehalten.
- Löscht der Kern ein Fach, während ein Dienst offline ist, bleibt dessen Datenrest liegen und wird beim nächsten Abgleich als Fach zurückgeholt (lieber nichts verlieren).
- Fachnamen führt nur der Kern; Lesenachweis und Register kennen nur die Fach-ID.
- Gesamtfortschritt eines Fachs = Mittel der `progress`-Werte aller erreichbaren Dienste, die einen melden (`GET /api/subjects/{id}/overview`, `parts` zeigt die Teile).
  Neue Dienste zählen automatisch mit. Das Register meldet keinen (es hat kein Ziel), zeigt nur Zahlen.
- Lesen: Prozent des Fachs = Mittel der Prozentwerte der Pensen (jedes Pensum gleich viel, Seiten und Kapitel lassen sich nicht addieren).
- Karteikarten: Fortschritt = Anteil der Karten auf Lernstufe 4 oder höher („sicher gelernt“, Wiederholung nach 8 Tagen oder mehr).
- Register: Name im Register eindeutig (Groß/Klein egal), gleicher Name in einem anderen Register bleibt getrennt; gleicher Name im selben Register ergänzt die Stellen.
  Dateien: `register.json` (Einträge, JSON-Feld `kind` bleibt für alte Daten erhalten) und `registers.json` (Register).
- Leitner-Stufen: 0, 1, 2, 4, 8, 16 Tage. Falsche Karten sind sofort wieder fällig.
- Ergebnisse der KI sind immer nur Vorschläge, die der Nutzer prüft.
- Aufgaben (Umfang eines Fachs) liegen bewusst im Kern, nicht in einem eigenen Dienst: sie gehören zum Fach selbst
  (wie der Name), nicht zu einem bestimmten Lernweg. Das Domänenmodell des Kerns wächst dadurch mit; das ist hier
  gewollt, abweichend von der sonstigen Regel „Erweitern = Dienst, nie Kern“.
- `/api/registry` (Selbstanmeldung der Dienste) bleibt bewusst ohne Login erreichbar, da Dienste den Kern intern
  über `http://kern:8000` ansprechen (nicht über die Oberfläche) und keine eigenen Zugangsdaten haben. War schon vor
  dem Login offen erreichbar; das Risiko ändert sich durch den Login nicht, nur die eigentlichen Daten sind jetzt
  geschützt. Wer die App ins offene Internet stellt, sollte das wissen.
- Neue Dienste (aus `dienst-vorlage`) binden ihre eigene Oberfläche nicht mehr mit eigenem CSS/JS, sondern über
  `/ui-kit.css` und `/ui-kit.js` vom Kern-Frontend. Absoluter Pfad genügt, weil Oberfläche und alle Dienste hinter
  einem Nginx-Origin liegen (auch im Reiter-iframe). Folgt die Seite nicht dem Hell/Dunkel-Umschalter der App
  (nur `prefers-color-scheme`), weil der iframe ein eigenes Dokument ist.
- Eigene Oberfläche eines Dienstes (`ui.html`) ruft ihre eigene API immer relativ OHNE führenden Schrägstrich auf
  (z. B. `call('GET', 'dozenten')`, nicht `/api/dozenten`), weil die Seite selbst unter `/api/<dienst>/ui` hängt und
  der Kern `/api/<dienst>/<rest>` an den Dienst weiterreicht. Ein führender `/api/...`-Pfad träfe stattdessen den
  Kern direkt (nur für Kern-eigene Routen wie `/api/subjects/{id}` richtig, nie für die eigenen Routen des Dienstes).
- Falle beim Schreiben von Ports/Repositories: eine Methode `list(...)` im selben Klassenkörper VOR einer späteren
  Methode mit Rückgabetyp `list[Etwas]` lässt Python beim Import abstürzen ("'function' object is not subscriptable"),
  weil der Name `list` in der Klasse da schon die Methode meint, nicht mehr den eingebauten Typ. Abhilfe: ganz oben
  `from __future__ import annotations`. Tests, die nur mit einem In-Memory-Repo laufen, decken das nicht auf – erst
  der echte Import (z. B. `app/main.py`, Docker-Start) merkt es.
- Datei-Uploads (FastAPI `UploadFile`) brauchen `python-multipart` in `requirements.txt`, sonst startet der Dienst
  nicht; einfache Formularfelder neben `UploadFile` müssen explizit `= Form(...)` sein, sonst hält FastAPI sie für
  Query-Parameter.
- Der Kern reicht beim Weiterleiten (`/api/<dienst>/...`) nur `content-type` durch, keine weiteren Antwort-Header
  (z. B. `Content-Disposition` geht verloren). Für Dateinamen beim Herunterladen das `download`-Attribut des
  `<a>`-Tags nutzen, nicht auf den Header verlassen.
- Gleiche Falle wie bei `list(...)`, aber auf Instanz-Ebene statt Klasse: ein Attribut `self.original = {}` in
  `__init__` überschreibt in derselben Klasse stillschweigend eine Methode `def original(self, ...)` für diese
  Instanz (`TypeError: 'dict' object is not callable` beim nächsten Aufruf) – passiert leicht in Test-Fakes, die
  Port-Methodennamen als naheliegende Attributnamen wiederverwenden. Abhilfe: Attribut anders nennen (z. B.
  `self._original`), nie denselben Namen wie eine Methode der Klasse.
