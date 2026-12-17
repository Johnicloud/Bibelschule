// Kategorien im Lexikon (Person, Ort, Begriff und eigene): Zählen, Filtern, Sortieren, Herkunft aus dem Register.
// Einzige Stelle für diese Regeln; GlossarView und LexikonUebernahme nutzen nur sie.
import { buchstabeVon, sortSchluessel } from './alphabet.js'

export const BEGRIFF = 'begriff'
export const ALLE = 'alle'

// Falls /kategorien (noch) nicht antwortet: die festen drei.
export const FESTE_KATEGORIEN = [
  { schluessel: 'person', name: 'Person', mehrzahl: 'Personen', eigen: false },
  { schluessel: 'ort', name: 'Ort', mehrzahl: 'Orte', eigen: false },
  { schluessel: BEGRIFF, name: 'Begriff', mehrzahl: 'Begriffe', eigen: false },
]

// Art des Registers (personen | orte | allgemein) -> Kategorie, oder null
export function kategorieAusRegisterArt(art) {
  return { personen: 'person', orte: 'ort' }[art] || null
}

export const kategorieVon = (e) => e?.kategorie || BEGRIFF

/** Anzahl je Kategorie plus `alle`; Einträge mit unbekannter Kategorie zählen als Begriff. */
export function anzahlen(eintraege, kategorien) {
  const bekannt = new Set(kategorien.map((k) => k.schluessel))
  const z = Object.fromEntries(kategorien.map((k) => [k.schluessel, 0]))
  for (const e of eintraege) {
    const k = bekannt.has(kategorieVon(e)) ? kategorieVon(e) : BEGRIFF
    z[k] = (z[k] || 0) + 1
  }
  return { ...z, [ALLE]: eintraege.length }
}

/** (eintrag) => Rang der Kategorie (Reihenfolge wie in `kategorien`, Unbekanntes wie Begriff). */
export function rangFunktion(kategorien) {
  const rang = new Map(kategorien.map((k, i) => [k.schluessel, i]))
  const begriff = rang.get(BEGRIFF) ?? kategorien.length
  return (e) => rang.get(kategorieVon(e)) ?? begriff
}

/** Überschrift einer Kategorie (Mehrzahl), z. B. „Personen“. */
export function kategorieTitel(kategorien, schluessel) {
  const k = kategorien.find((x) => x.schluessel === schluessel) || kategorien.find((x) => x.schluessel === BEGRIFF)
  return k?.mehrzahl || k?.name || 'Begriffe'
}

/** Für Gruppen: Schlüssel der Kategorie, Unbekanntes wird Begriff. */
export function gruppenSchluessel(kategorien) {
  const bekannt = new Set(kategorien.map((k) => k.schluessel))
  return (e) => (bekannt.has(kategorieVon(e)) ? kategorieVon(e) : BEGRIFF)
}

/**
 * Sichtbare Liste: nach Kategorie gefiltert (`wahl` = 'alle' oder Schlüssel), alphabetisch (Ä wie A),
 * mit `nachKategorie` erst nach Kategorie-Reihenfolge, darin alphabetisch.
 */
export function lexikonListe(eintraege, { wahl = ALLE, kategorien = FESTE_KATEGORIEN, nachKategorie = false } = {}) {
  const gruppe = gruppenSchluessel(kategorien)
  const basis = wahl === ALLE ? eintraege : eintraege.filter((e) => gruppe(e) === wahl)
  const rang = rangFunktion(kategorien)
  return [...basis].sort((a, b) => (nachKategorie ? rang(a) - rang(b) : 0)
    || sortSchluessel(a.wort).localeCompare(sortSchluessel(b.wort), 'de') || a.wort.localeCompare(b.wort, 'de'))
}

export { buchstabeVon }
