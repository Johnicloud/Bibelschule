// Buchstaben-Sprung im Register: gleiche Regel wie name_sort_key im Register-Dienst
// (Ä wie A, Ö wie O, Ü wie U, ß wie ss, Groß/Klein egal).
export const BUCHSTABEN = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ', '#']

export function sortSchluessel(text) {
  return (text || '').trim().normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replace(/ß/g, 'ss')
}

// Anfangsbuchstabe für die A–Z-Leiste; alles außer a–z (Ziffern, Zeichen) landet unter „#“.
export function buchstabeVon(name) {
  const c = sortSchluessel(name).charAt(0)
  return c >= 'a' && c <= 'z' ? c.toUpperCase() : '#'
}

// Erster Eintrag, dessen Name mit dem Präfix beginnt; sonst der erste, der danach kommt; sonst der letzte.
export function indexFuerPraefix(namen, praefix) {
  const p = sortSchluessel(praefix)
  if (!p || !namen.length) return -1
  const schluessel = namen.map(sortSchluessel)
  const genau = schluessel.findIndex((s) => s.startsWith(p))
  if (genau >= 0) return genau
  const danach = schluessel.findIndex((s) => s > p)
  return danach >= 0 ? danach : namen.length - 1
}

// Für einen Buchstaben der Leiste: erster Eintrag mit diesem Buchstaben, sonst der nächste vorhandene Buchstabe.
export function indexFuerBuchstabe(namen, buchstabe) {
  const b = namen.map(buchstabeVon)
  const start = BUCHSTABEN.indexOf(buchstabe)
  for (let i = start; i < BUCHSTABEN.length; i++) {
    const idx = b.indexOf(BUCHSTABEN[i])
    if (idx >= 0) return idx
  }
  // nach dem letzten vorhandenen Buchstaben: zum letzten Eintrag
  return namen.length ? namen.length - 1 : -1
}
