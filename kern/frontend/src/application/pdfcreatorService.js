// Anwendungsschicht: PDF-Vorlagen. Füllt die mitgelieferte Vorlage „Lesenachweis Pflichtlektüre“ und öffnet sie
// zum Drucken/Herunterladen (siehe pdf.js).
import { pdfZeigen } from './pdf'

const STANDARD_VORLAGE_ID = 'lesenachweis-pflichtlektuere'
const MAX_BUECHER = 6

// Feld „Name, Vorname“ der Vorlage: Nachname zuerst. Fehlt eines, steht nur das andere da (ohne Komma).
export function nameVorname(vorname, nachname) {
  const v = (vorname || '').trim()
  const n = (nachname || '').trim()
  return v && n ? `${n}, ${v}` : n || v
}

// Bezeichnung des Druckblatts (Dokumenttitel, Dateiname): nur Fach und welcher Nachweis, sonst nichts.
export function lesenachweisTitel(fach, pensum = null) {
  const f = (fach || '').trim()
  const p = (pensum || '').trim()
  return p ? `${f} – Lesenachweis ${p}` : `${f} – Lesenachweis (alles)`
}

// Dateiname wie der Titel; Zeichen, mit denen Windows/macOS/iOS Probleme haben, werden zu Leerzeichen.
// Umlaute und Gedankenstrich bleiben (gleiche Regel wie dateiname() im pdfcreator).
export function lesenachweisDateiname(titel) {
  const name = (titel || '').replace(/[/\\:*?"<>|\u0000-\u001f]/g, ' ').replace(/\s+/g, ' ').replace(/^[. ]+|[. ]+$/g, '')
  return `${name || 'Lesenachweis'}.pdf`
}

export function createPdfcreatorService(api) {
  return {
    // person: { vorname, nachname, gemeinde } aus dem Exportformular. pensum: Name des einzelnen Pensums,
    // leer = Gesamtnachweis des Fachs
    async lesenachweisExportieren(fach, person, buecher, fenster, pensum = null) {
      const titel = lesenachweisTitel(fach, pensum)
      const blob = await api.fuellen(STANDARD_VORLAGE_ID, {
        titel,
        werte: { fach, name: nameVorname(person.vorname, person.nachname), gemeinde: (person.gemeinde || '').trim() },
        // kapitel: Anzahl bei Kapitel-Pensen, daraus rechnet der pdfcreator eine Summenzeile
        buecher: buecher.slice(0, MAX_BUECHER).map((b) => ({
          titel: b.titel, seiten: String(b.seiten), kapitel: Number.isInteger(b.kapitel) ? b.kapitel : null,
        })),
      })
      pdfZeigen(fenster, blob, lesenachweisDateiname(titel))
    },
  }
}
