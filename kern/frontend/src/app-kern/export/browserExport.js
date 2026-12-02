// Browser-Seite des Exports: Datei speichern, in die Zwischenablage kopieren, drucken (A4).

/** Datei im Browser speichern (am iPhone: „Laden“-Dialog von Safari). */
export function herunterladen(inhalt, name, typ) {
  const blob = inhalt instanceof Blob ? inhalt : new Blob([inhalt], { type: typ })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.rel = 'noopener'
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000) // Safari braucht die URL noch kurz nach dem Klick
}

/** Text in die Zwischenablage; Rückfall über ein unsichtbares Textfeld (ältere Browser, kein HTTPS). */
export async function kopieren(text) {
  try {
    await navigator.clipboard.writeText(text)
    return
  } catch { /* Rückfall unten */ }
  const feld = document.createElement('textarea')
  feld.value = text
  feld.setAttribute('readonly', '')
  feld.style.cssText = 'position:fixed;top:0;left:0;opacity:0'
  document.body.appendChild(feld)
  feld.select()
  const ok = document.execCommand('copy')
  feld.remove()
  if (!ok) throw new Error('Kopieren ist in diesem Browser nicht erlaubt.')
}

// Druck: Der Baustein legt einen eigenen Bereich direkt in <body>. Am Bildschirm ist er unsichtbar, beim Drucken
// ist nur er sichtbar. So braucht keine App eigene @media-print-Regeln, und Dunkelmodus/Navigation stören nicht.
const STIL = `
#ak-druckbereich { display: none; }
@media print {
  @page { size: A4; margin: 16mm 14mm 16mm 16mm; }
  html.ak-druck-aktiv, html.ak-druck-aktiv body { background: #fff !important; color: #000 !important; }
  html.ak-druck-aktiv body > *:not(#ak-druckbereich) { display: none !important; }
  html.ak-druck-aktiv #ak-druckbereich { display: block; font: 10.5pt/1.35 system-ui, -apple-system, "Segoe UI", sans-serif; color: #000; }
  #ak-druckbereich header { margin: 0 0 6mm; border-bottom: 0.6pt solid #000; padding-bottom: 2mm; }
  #ak-druckbereich h1 { font-size: 15pt; margin: 0 0 1mm; }
  #ak-druckbereich header p { margin: 0; font-size: 9pt; color: #444; }
  #ak-druckbereich table { width: 100%; border-collapse: collapse; }
  #ak-druckbereich thead { display: table-header-group; }
  #ak-druckbereich th { text-align: left; font-size: 9pt; border-bottom: 0.6pt solid #000; padding: 1mm 2mm 1mm 0; }
  #ak-druckbereich td { vertical-align: top; padding: 1.2mm 2mm 1.2mm 0; border-bottom: 0.3pt solid #bbb; }
  #ak-druckbereich td:first-child { font-weight: 600; width: 32%; }
  #ak-druckbereich tr { break-inside: avoid; }
  #ak-druckbereich .ak-spalten { columns: 3; column-gap: 8mm; margin: 0; padding: 0; list-style: none; }
  #ak-druckbereich .ak-spalten li { break-inside: avoid; padding: 0.6mm 0; border-bottom: 0.3pt solid #ddd; }
  #ak-druckbereich h2.ak-gruppe { font-size: 12pt; margin: 5mm 0 2mm; break-after: avoid; }
  #ak-druckbereich h2.ak-gruppe small { font-weight: normal; font-size: 9pt; color: #555; }
}`

function bereich() {
  if (!document.getElementById('ak-druck-stil')) {
    const stil = document.createElement('style')
    stil.id = 'ak-druck-stil'
    stil.textContent = STIL
    document.head.appendChild(stil)
  }
  let el = document.getElementById('ak-druckbereich')
  if (!el) {
    el = document.createElement('div')
    el.id = 'ak-druckbereich'
    document.body.appendChild(el)
  }
  return el
}

function aufraeumen() {
  document.documentElement.classList.remove('ak-druck-aktiv')
  const el = document.getElementById('ak-druckbereich')
  if (el) el.innerHTML = ''
}

/**
 * Druckt das übergebene HTML (aus druckHtml) auf A4. „Als PDF sichern“ geht über denselben Druckdialog.
 * Aufgeräumt wird erst bei der nächsten Berührung der Seite: Safari auf dem iPhone meldet das Ende des
 * Druckdialogs nicht zuverlässig, und ein zu frühes Aufräumen würde ein leeres Blatt drucken.
 */
export function drucken(html, { titel } = {}) {
  aufraeumen()
  bereich().innerHTML = html
  document.documentElement.classList.add('ak-druck-aktiv')
  const alterTitel = document.title
  if (titel) document.title = titel // Chrome/Safari schlagen den Titel als PDF-Dateinamen vor
  const zurueck = () => {
    document.title = alterTitel
    aufraeumen()
    window.removeEventListener('pointerdown', zurueck, true)
    window.removeEventListener('keydown', zurueck, true)
  }
  setTimeout(() => {
    window.print()
    window.addEventListener('pointerdown', zurueck, true)
    window.addEventListener('keydown', zurueck, true)
  }, 50)
}
