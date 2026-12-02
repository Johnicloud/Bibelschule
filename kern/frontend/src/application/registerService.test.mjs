// Tests der Beziehungs-Hilfen (ohne Browser): node --test src/application/registerService.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { beziehungsGruppen, beziehungsOptionen, familie } from './registerService.js'

const r = (m, w, n, mehrzahl) => ({ m, w, n, mehrzahl })
const arten = [
  { id: 'ehe', name: 'Ehe', gegenseitig: true, rolle_a: r('Ehemann', 'Ehefrau', 'Ehepartner', 'Ehepartner'), rolle_b: r('Ehemann', 'Ehefrau', 'Ehepartner', 'Ehepartner') },
  { id: 'el', name: 'Eltern und Kinder', gegenseitig: false, rolle_a: r('Vater', 'Mutter', 'Elternteil', 'Eltern'), rolle_b: r('Sohn', 'Tochter', 'Kind', 'Kinder') },
  { id: 'fr', name: 'Freund', gegenseitig: true, rolle_a: r('Freund', 'Freund', 'Freund', 'Freund'), rolle_b: r('Freund', 'Freund', 'Freund', 'Freund') },
]

test('Optionen: Bezeichnung der anderen Person mit Seite und Geschlecht', () => {
  const o = beziehungsOptionen(arten)
  assert.deepEqual(o.filter((x) => x.art_id === 'ehe').map((x) => x.titel), ['Ehemann', 'Ehefrau', 'Ehepartner'])
  assert.deepEqual(o.find((x) => x.titel === 'Tochter'), { schluessel: 'el|b|w', art_id: 'el', seite: 'b', geschlecht: 'w', titel: 'Tochter', gruppe: 'Eltern und Kinder' })
  assert.deepEqual(o.filter((x) => x.art_id === 'fr').map((x) => x.schluessel), ['fr|a|'])
})

const b = (id, art_id, seite, rolle, mehrzahl, rolle_mehrzahl, standard, name) =>
  ({ id, art_id, seite, rolle, mehrzahl, rolle_mehrzahl, standard, andere: { id: name, name } })

test('Gruppen: eine Person, alle gleich, gemischt', () => {
  const g = beziehungsGruppen([
    b(1, 'ehe', 'a', 'Ehefrau', 'Ehepartner', 'Ehefrauen', 'ehe', 'Sara'),
    b(2, 'el', 'b', 'Sohn', 'Kinder', 'Söhne', 'eltern', 'Isaak'),
    b(3, 'el', 'b', 'Sohn', 'Kinder', 'Söhne', 'eltern', 'Ismael'),
    b(4, 'el', 'a', 'Vater', 'Eltern', 'Väter', 'eltern', 'Terach'),
    b(5, 'el', 'a', 'Mutter', 'Eltern', 'Mütter', 'eltern', 'Amathlai'),
  ])
  assert.deepEqual(g.map((x) => x.titel), ['Ehefrau', 'Söhne', 'Eltern'])
  const f = familie([...g.flatMap((x) => x.eintraege)])
  assert.equal(f.partner.length, 1)
  assert.equal(f.kinder.length, 2)
  assert.equal(f.eltern.length, 2)
  assert.equal(f.leer, false)
  assert.equal(familie([]).leer, true)
})
