// Anwendungsschicht: Register. Mehrere Stellen dürfen mit Semikolon oder Zeilenumbruch getrennt sein,
// der Dienst zerlegt und prüft sie.

// Koordinaten kommen von Hand aus einem einzigen Textfeld „Breite, Länge“ (keine Geocoding-API verdrahtet).
export function parseKoordinaten(text) {
  const t = (text || '').trim()
  if (!t) return { lat: null, lon: null }
  const teile = t.split(/[,;]\s*|\s+/).filter(Boolean).map(Number)
  if (teile.length !== 2 || teile.some(Number.isNaN)) {
    throw new Error('Koordinaten als „Breite, Länge“ angeben, z. B. 52.52, 13.405.')
  }
  const [lat, lon] = teile
  return { lat, lon }
}

export function formatKoordinaten(e) {
  return e.lat == null ? '' : `${e.lat}, ${e.lon}`
}

// Link zu OpenStreetMap statt eines eingebetteten <iframe> (Datenschutz/CSP: kein Drittanbieter-Dokument
// im eigenen Origin). Der Kachel-Ausschnitt daneben ist nur ein einzelnes Bild, kein interaktives Embed.
export function kartenLink(lat, lon) {
  return `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=15/${lat}/${lon}`
}

export function kartenKachelUrl(lat, lon, zoom = 14) {
  const n = 2 ** zoom
  const x = Math.floor(((lon + 180) / 360) * n)
  const latRad = (lat * Math.PI) / 180
  const y = Math.floor(((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * n)
  return `https://tile.openstreetmap.org/${zoom}/${x}/${y}.png`
}

export const REGISTER_ARTEN = [
  { wert: 'personen', titel: 'Personen' },
  { wert: 'orte', titel: 'Orte' },
  { wert: 'allgemein', titel: 'Allgemein' },
]

export const FELDTYPEN = [
  { wert: 'text', titel: 'Text' },
  { wert: 'langtext', titel: 'Langer Text' },
  { wert: 'zahl', titel: 'Zahl' },
  { wert: 'datum', titel: 'Datum' },
  { wert: 'auswahl', titel: 'Auswahl', mehrfach: true },
  { wert: 'person', titel: 'Verweis auf Person', mehrfach: true },
  { wert: 'ort', titel: 'Verweis auf Ort', mehrfach: true },
  { wert: 'bibelstelle', titel: 'Bibelstelle', mehrfach: true },
  { wert: 'ereignisse', titel: 'Ereignisse (Text + Stellen)' },
]

// Lexikon speichert Stellen kanonisch („Joh.3.16“), angezeigt und eingegeben werden sie als „Joh 3,16“.
export function lexikonStelle(stelle) {
  const teile = stelle.split('.')
  return teile.length >= 3 ? `${teile[0]} ${teile[1]},${teile[2]}` : stelle
}

// Auswahl für eine Beziehung aus Sicht einer Person: Bezeichnung der ANDEREN Person, z. B. „Ehefrau“ ->
// { art_id, seite: 'a', geschlecht: 'w' }. Gegenseitige Arten (Ehe, Geschwister) haben nur Seite a.
export function beziehungsOptionen(arten) {
  const out = []
  for (const art of arten) {
    const seiten = art.gegenseitig ? ['a'] : ['a', 'b']
    for (const seite of seiten) {
      const r = seite === 'a' ? art.rolle_a : art.rolle_b
      // männlich, weiblich und (wenn anders benannt) offen, z. B. Vater, Mutter, Elternteil
      const varianten = r.m === r.w ? [['', r.n]] : [['m', r.m], ['w', r.w], ...(r.n !== r.m && r.n !== r.w ? [['', r.n]] : [])]
      for (const [geschlecht, titel] of varianten) {
        out.push({ schluessel: `${art.id}|${seite}|${geschlecht}`, art_id: art.id, seite, geschlecht, titel, gruppe: art.name })
      }
    }
  }
  return out
}

// Beziehungen einer Person nach Art und Seite gruppiert: „Ehefrau: Sara“, „Kinder: Isaak, Ismael“.
export function beziehungsGruppen(liste) {
  const gruppen = []
  for (const b of liste) {
    const key = `${b.art_id}|${b.seite}`
    let g = gruppen.find((x) => x.key === key)
    if (!g) gruppen.push((g = { key, art_name: b.art_name, standard: b.standard, seite: b.seite, eintraege: [] }))
    g.eintraege.push(b)
  }
  // eine Person: ihre Bezeichnung; alle gleich: deren Mehrzahl (Söhne); gemischt: Mehrzahl der Art (Kinder)
  for (const g of gruppen) {
    const e = g.eintraege
    g.titel = e.length === 1 ? e[0].rolle : new Set(e.map((x) => x.rolle)).size === 1 ? e[0].rolle_mehrzahl : e[0].mehrzahl
  }
  return gruppen
}

// Familie um eine Person: Großeltern, Eltern, Ehepartner, Geschwister, Kinder, Enkel (aus den Standardarten).
export function familie(liste) {
  const nimm = (standard, seite) => liste.filter((b) => b.standard === standard && (seite == null || b.seite === seite))
  const f = { grosseltern: nimm('grosseltern', 'a'), eltern: nimm('eltern', 'a'), partner: nimm('ehe'),
    geschwister: nimm('geschwister'), kinder: nimm('eltern', 'b'), enkel: nimm('grosseltern', 'b') }
  f.leer = !Object.values(f).some((l) => l.length)
  return f
}

export function createRegisterService(api) {
  return {
    registers: (subjectId) => api.registers(subjectId),
    create: (subjectId, name, art) => api.createRegister(subjectId, name.trim(), art),
    rename: (id, name, art) => api.renameRegister(id, name.trim(), art),
    entriesOfSubject: (subjectId) => api.entriesOfSubject(subjectId),
    felder: (subjectId, bereich) => api.felder(subjectId, bereich),
    createFeld: (feld) => api.createFeld(feld),
    updateFeld: (id, aenderung) => api.updateFeld(id, aenderung),
    deleteFeld: (id, bestaetigt) => api.deleteFeld(id, bestaetigt),
    reihenfolge: (subjectId, ids) => api.reihenfolge(subjectId, ids),
    gruppen: (subjectId, bereich) => api.gruppen(subjectId, bereich),
    createGruppe: (subjectId, name, bereich) => api.createGruppe(subjectId, name.trim(), bereich),
    renameGruppe: (id, name) => api.renameGruppe(id, name.trim()),
    deleteGruppe: (id) => api.deleteGruppe(id),
    steckbrief: (entryId) => api.steckbrief(entryId),
    setWerte: (entryId, werte) => api.setWerte(entryId, werte),
    setGruppen: (entryId, gruppen) => api.setGruppen(entryId, gruppen),
    lexikonVorschlaege: (ids) => api.lexikonVorschlaege(ids),
    // Personen und Orte eines Fachs (für Auswahl und Verweise): eine Stelle für alle Aufrufer
    async personenUndOrte(subjectId) {
      const [regs, eintraege] = await Promise.all([api.registers(subjectId), api.entriesOfSubject(subjectId)])
      const art = Object.fromEntries(regs.map((r) => [r.id, r.art]))
      const sortiert = (l) => l.map((e) => ({ id: e.id, name: e.name, register_id: e.register_id, geschlecht: e.geschlecht || '' }))
        .sort((a, b) => a.name.localeCompare(b.name, 'de'))
      return { personen: sortiert(eintraege.filter((e) => art[e.register_id] === 'personen')),
        orte: sortiert(eintraege.filter((e) => art[e.register_id] === 'orte')) }
    },
    beziehungsarten: (subjectId) => api.beziehungsarten(subjectId),
    createBeziehungsart: (subjectId, { rolleA, rolleB, gegenseitig }) =>
      api.createBeziehungsart({ subject_id: subjectId, rolle_a: rolleA.trim(), rolle_b: (rolleB || '').trim(), gegenseitig }),
    deleteBeziehungsart: (id, bestaetigt) => api.deleteBeziehungsart(id, bestaetigt),
    beziehungen: (entryId) => api.beziehungen(entryId),
    // b: { person_id, art_id, seite, geschlecht, andere_id | neue_person, stellen, notiz }
    saveBeziehung: (id, b) => (id ? api.updateBeziehung(id, b) : api.createBeziehung(b)),
    deleteBeziehung: (id) => api.deleteBeziehung(id),
    setGeschlecht: (entryId, g) => api.setGeschlecht(entryId, g),
    beziehungsTexte: (subjectId) => api.beziehungsTexte(subjectId),
    remove: (id) => api.deleteRegister(id),
    entries: (registerId, sort) => api.entries(registerId, sort),
    passages: (registerId) => api.passages(registerId),
    add: (registerId, e) => {
      const { lat, lon } = parseKoordinaten(e.koordinaten)
      return api.addEntry({ register_id: registerId, name: e.name.trim(), refs: [e.refs], lat, lon })
    },
    update: (id, e) => api.updateEntry(id, { name: e.name.trim(), refs: [e.refs] }),
    removeEntry: (id) => api.deleteEntry(id),
    setLocation: (id, text) => {
      const { lat, lon } = parseKoordinaten(text)
      return api.setLocation(id, lat, lon)
    },
    async exportieren(registerId, opts, dateiname) {
      const blob = await api.exportieren(registerId, opts)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = dateiname
      a.click()
      URL.revokeObjectURL(url)
    },
  }
}
