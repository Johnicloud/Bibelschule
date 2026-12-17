// Zerlegt den Text einer Karteikarte (oder eines Lexikon-/Notiz-Felds) in Blöcke, damit Stichpunkte als echte
// Liste erscheinen. Reine Funktion, kein HTML: angezeigt wird über `KartenText.vue` (Vue escaped alles),
// gedruckt über das Gegenstück `karteikarten/app/domain/kartentext.py` (gleiche Regeln).
//
// Regeln:
// - Zeile beginnt mit „- “, „. “, „• “ oder „* “ (vorne Leerzeichen erlaubt) → Aufzählungspunkt.
// - Mindestens zwei aufeinanderfolgende Zeilen mit „1. “ / „2) “ … → nummerierte Liste. Eine einzelne Zeile
//   wie „1. Mose 3,15“ bleibt normaler Text.
// - Aufeinanderfolgende Punkte bilden eine Liste, alles andere bleibt Zeile für Zeile wie getippt.

const PUNKT = /^\s*[-.•*]\s+(.*)$/
const NUMMER = /^\s*(\d{1,3})[.)]\s+(.*)$/

export function zerlegeKartentext(text) {
  const zeilen = String(text ?? '').replace(/\r\n?/g, '\n').split('\n')
  const bloecke = []
  let i = 0
  while (i < zeilen.length) {
    if (PUNKT.test(zeilen[i])) {
      const punkte = []
      while (i < zeilen.length && PUNKT.test(zeilen[i])) punkte.push(zeilen[i++].match(PUNKT)[1])
      bloecke.push({ art: 'punkte', punkte })
      continue
    }
    const n = zeilen[i].match(NUMMER)
    if (n && i + 1 < zeilen.length && NUMMER.test(zeilen[i + 1])) {
      const punkte = []
      while (i < zeilen.length && NUMMER.test(zeilen[i])) punkte.push(zeilen[i++].match(NUMMER)[2])
      bloecke.push({ art: 'nummern', start: Number(n[1]), punkte })
      continue
    }
    const letzter = bloecke[bloecke.length - 1]
    if (letzter?.art === 'text') letzter.zeilen.push(zeilen[i])
    else bloecke.push({ art: 'text', zeilen: [zeilen[i]] })
    i++
  }
  return bloecke
}

export function hatListe(text) {
  return zerlegeKartentext(text).some((b) => b.art !== 'text')
}
