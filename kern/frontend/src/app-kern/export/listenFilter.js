// „Eingabe filtert Liste“: Während man in ein Feld tippt, zeigt die Liste nur passende Einträge.
// Gesucht wird im ganzen Text (nicht nur am Anfang); Groß/Klein und Umlaute egal (ä = a = ae, ß = ss),
// ab 4 Zeichen wird ein Tippfehler toleriert. Reihenfolge: exakt, Anfang, Wortanfang, irgendwo, unscharf.
import { computed, unref } from 'vue'

export const RANG = { exakt: 0, anfang: 1, wortanfang: 2, irgendwo: 3, unscharf: 4 }
const UMLAUT = { ä: 'a', ö: 'o', ü: 'u', ß: 'ss' }

/**
 * Normalisiert Text für den Vergleich und merkt sich je Zeichen die Stelle im Original (für die Hervorhebung).
 * ä/ae -> a, ö/oe -> o, ü/ue -> u, ß -> ss, Akzente weg, klein.
 */
export function normalisiert(text) {
  const zeichen = []
  const stelle = []
  const quelle = String(text ?? '')
  for (let i = 0; i < quelle.length; i++) {
    const klein = quelle[i].toLowerCase()
    const basis = UMLAUT[klein] ?? klein.normalize('NFKD').replace(/\p{M}/gu, '')
    for (const c of basis) {
      // „ae“, „oe“, „ue“ wie ä, ö, ü: das e nach a/o/u fällt weg (auf beiden Seiten gleich, also passend)
      if (c === 'e' && 'aou'.includes(zeichen[zeichen.length - 1]) && stelle[stelle.length - 1] !== i) continue
      zeichen.push(c)
      stelle.push(i)
    }
  }
  return { text: zeichen.join(''), stelle }
}

const istBuchstabe = (c) => /[\p{L}\p{N}]/u.test(c || '')

// Levenshtein-Abstand höchstens 1 (ein Zeichen falsch, zu viel oder zu wenig)?
function hoechstensEinFehler(a, b) {
  if (Math.abs(a.length - b.length) > 1) return false
  let i = 0
  let j = 0
  let fehler = 0
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { i++; j++; continue }
    if (++fehler > 1) return false
    if (a.length > b.length) i++
    else if (b.length > a.length) j++
    else { i++; j++ }
  }
  return fehler + (a.length - i) + (b.length - j) <= 1
}

function unscharfTreffer(n, q) {
  for (const m of n.text.matchAll(/[\p{L}\p{N}]+/gu)) {
    const wort = m[0]
    if (hoechstensEinFehler(wort, q) || hoechstensEinFehler(wort.slice(0, q.length), q)
      || hoechstensEinFehler(wort.slice(0, q.length + 1), q)) {
      return { start: m.index, ende: m.index + Math.min(wort.length, q.length) }
    }
  }
  return null
}

/**
 * Treffer der Suche im Text: { rang, start, ende } (Stellen im Original) oder null.
 * `unscharf`: ab 4 Zeichen einen Tippfehler zulassen.
 */
export function treffer(text, suche, { unscharf = true } = {}) {
  const q = normalisiert(suche).text.trim()
  if (!q) return null
  const n = normalisiert(text)
  const imOriginal = (s, e) => ({ start: n.stelle[s], ende: n.stelle[e - 1] + 1 })
  if (n.text.trim() === q) return { rang: RANG.exakt, ...imOriginal(0, n.text.length) }
  let pos = n.text.indexOf(q)
  let bester = null
  while (pos >= 0) {
    const rang = pos === 0 ? RANG.anfang : !istBuchstabe(n.text[pos - 1]) ? RANG.wortanfang : RANG.irgendwo
    if (!bester || rang < bester.rang) bester = { rang, ...imOriginal(pos, pos + q.length) }
    if (rang <= RANG.wortanfang) break
    pos = n.text.indexOf(q, pos + 1)
  }
  if (bester || !unscharf || q.length < 4) return bester
  const u = unscharfTreffer(n, q)
  return u && { rang: RANG.unscharf, ...imOriginal(u.start, u.ende) }
}

/** Text in Stücke zum Hervorheben: [{ text, treffer: true|false }, …]. */
export function stuecke(text, suche, optionen) {
  const t = String(text ?? '')
  const tr = suche ? treffer(t, suche, optionen) : null
  if (!tr) return [{ text: t, treffer: false }]
  return [
    { text: t.slice(0, tr.start), treffer: false },
    { text: t.slice(tr.start, tr.ende), treffer: true },
    { text: t.slice(tr.ende), treffer: false },
  ].filter((s) => s.text)
}

/**
 * Filtert und sortiert: nur Einträge mit Treffer, nach Rang, bei gleichem Rang in der alten Reihenfolge.
 * `text(eintrag)` liefert den durchsuchten Text (auch ein Array von Texten, dann zählt der beste).
 */
export function filtern(eintraege, suche, { text = (e) => e.name, unscharf = true } = {}) {
  if (!normalisiert(suche).text.trim()) return eintraege
  const mitRang = []
  eintraege.forEach((e, i) => {
    const texte = [].concat(text(e) ?? [])
    const raenge = texte.map((t) => treffer(t, suche, { unscharf })?.rang).filter((r) => r != null)
    if (raenge.length) mitRang.push({ e, rang: Math.min(...raenge), i })
  })
  return mitRang.sort((a, b) => a.rang - b.rang || a.i - b.i).map((x) => x.e)
}

/**
 * Vue: gefilterte Einträge zu einer Eingabe.
 *   const { sichtbar, aktiv, exakt } = useListenFilter(eintraege, computed(() => form.value.name))
 * `exakt`: es gibt einen Eintrag, der genau so heißt (für den Hinweis „gibt es schon“).
 */
export function useListenFilter(eintraege, suche, optionen = {}) {
  const text = optionen.text ?? ((e) => e.name)
  const aktiv = computed(() => !!normalisiert(unref(suche)).text.trim())
  const sichtbar = computed(() => filtern(unref(eintraege), unref(suche), { ...optionen, text }))
  const exakt = computed(() => aktiv.value && unref(eintraege).some((e) =>
    [].concat(text(e) ?? []).some((t) => treffer(t, unref(suche), { unscharf: false })?.rang === RANG.exakt)))
  return { sichtbar, aktiv, exakt }
}
