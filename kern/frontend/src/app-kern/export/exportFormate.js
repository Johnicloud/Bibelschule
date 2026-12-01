// Export-Formate des Bausteins „Export und Ansicht“ (reine Funktionen, kein DOM).
//
// Eine Spalte beschreibt ein Feld der Liste:
//   { key: 'name', titel: 'Name', wert: (zeile) => zeile.name }
//   { key: 'stellen', titel: 'Bibelstellen', wert: (z) => z.refs.map((r) => r.text), optional: true, standard: true }
// `wert` darf Text, Zahl, null oder ein Array liefern (Array -> „a; b; c“).
// `optional: true` heißt: vor dem Export an- und abwählbar, `standard` ist die Voreinstellung (Standard: an).

/** Zellwert als Text: Arrays mit „; “ verbunden, null/undefined leer. */
export function zellText(wert) {
  if (wert == null) return ''
  if (Array.isArray(wert)) return wert.map(zellText).filter(Boolean).join('; ')
  return String(wert)
}

/** Voreinstellung der optionalen Felder: { key: true|false }. */
export function standardAuswahl(spalten) {
  const auswahl = {}
  for (const s of spalten) if (s.optional) auswahl[s.key] = s.standard !== false
  return auswahl
}

/** Die Spalten, die mit der Auswahl tatsächlich exportiert werden (Pflichtfelder immer). */
export function aktiveSpalten(spalten, auswahl = {}) {
  return spalten.filter((s) => !s.optional || (auswahl[s.key] ?? s.standard !== false))
}

/** Zeilen als Tabelle aus Texten: [[zelle, …], …] in der Reihenfolge der Spalten. */
export function tabelle(spalten, zeilen) {
  return zeilen.map((z) => spalten.map((s) => zellText(s.wert ? s.wert(z) : z[s.key])))
}

// Excel/Numbers führen Zellen, die mit = + @ beginnen, als Formel aus. Ein vorangestelltes ' verhindert das.
// Ein Minus nur, wenn es keine Zahl ist (sonst bleiben Beträge wie -12,50 Zahlen).
const ZAHL = /^-?\d+([.,]\d+)*$/
function formelSicher(text) {
  if (/^[=+@\t\r]/.test(text) || (text.startsWith('-') && !ZAHL.test(text))) return `'${text}`
  return text
}
function csvZelle(text) {
  const t = formelSicher(text)
  return /[;"\r\n]/.test(t) || t !== t.trim() ? `"${t.replaceAll('"', '""')}"` : t
}

/**
 * CSV für Excel und Numbers: UTF-8 mit BOM, Semikolon, Zeilenende CRLF, erste Zeile = Spaltentitel.
 */
export function alsCsv(spalten, zeilen) {
  const kopf = spalten.map((s) => csvZelle(s.titel))
  const rumpf = tabelle(spalten, zeilen).map((z) => z.map(csvZelle).join(';'))
  return `\ufeff${[kopf.join(';'), ...rumpf].join('\r\n')}\r\n`
}

/**
 * Lesbarer Text: Titel, Unterstrich, Leerzeile, dann je Zeile „Erstes Feld – weitere Felder“.
 * Leere Felder fallen weg, so wird „ohne Bibelstellen“ zur reinen Namensliste.
 */
export function alsText(spalten, zeilen, { titel = '', untertitel = '' } = {}) {
  const kopf = titel ? [titel, '='.repeat(Math.min(titel.length, 60))] : []
  if (untertitel) kopf.push(untertitel)
  const rumpf = tabelle(spalten, zeilen).map((z) => z.filter(Boolean).join(' – '))
  return [...kopf, ...(kopf.length ? [''] : []), ...rumpf].join('\n') + '\n'
}

const UMLAUTE = { ä: 'ae', ö: 'oe', ü: 'ue', ß: 'ss', Ä: 'Ae', Ö: 'Oe', Ü: 'Ue' }
/** Teil eines Dateinamens: klein, Umlaute ausgeschrieben, nur a–z, 0–9 und Bindestrich. */
export function dateinamenTeil(text) {
  return String(text ?? '')
    .replace(/[äöüßÄÖÜ]/g, (c) => UMLAUTE[c])
    .normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
}

/** ISO-Datum (JJJJ-MM-TT) in Ortszeit. */
export function isoDatum(d = new Date()) {
  const zwei = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${zwei(d.getMonth() + 1)}-${zwei(d.getDate())}`
}

/** Dateiname aus App, Liste und Datum, z. B. „bibelschule-register-namen-2026-12-01.csv“. */
export function dateiname({ app, liste, endung, datum = new Date() }) {
  const teile = [app, ...(Array.isArray(liste) ? liste : [liste])].map(dateinamenTeil).filter(Boolean)
  return `${[...teile, isoDatum(datum)].join('-')}.${endung}`
}

/** Datum für Menschen: 01.12.2026 */
export function deDatum(d = new Date()) {
  return d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ESC[c])

/**
 * HTML der Druckansicht (wird in den Druckbereich gesetzt, siehe drucken.js).
 * Eine Spalte -> Namensliste in mehreren Spalten (spart Papier), sonst Tabelle mit wiederholtem Kopf.
 */
export function druckHtml(spalten, zeilen, { titel = '', untertitel = '' } = {}) {
  const daten = tabelle(spalten, zeilen)
  const kopf = `<header>${titel ? `<h1>${esc(titel)}</h1>` : ''}${untertitel ? `<p>${esc(untertitel)}</p>` : ''}</header>`
  if (spalten.length === 1) {
    return `${kopf}<ul class="ak-spalten">${daten.map(([t]) => `<li>${esc(t)}</li>`).join('')}</ul>`
  }
  const th = spalten.map((s) => `<th>${esc(s.titel)}</th>`).join('')
  const tr = daten.map((z) => `<tr>${z.map((t) => `<td>${esc(t)}</td>`).join('')}</tr>`).join('')
  return `${kopf}<table><thead><tr>${th}</tr></thead><tbody>${tr}</tbody></table>`
}
