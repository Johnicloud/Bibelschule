// Tests der Lexikon-Kategorien (ohne Browser): node --test src/application/lexikonKategorien.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { anzahlen, FESTE_KATEGORIEN, kategorieAusRegisterArt, kategorieTitel, lexikonListe, rangFunktion } from './lexikonKategorien.js'

const kat = [...FESTE_KATEGORIEN, { schluessel: 'volk', name: 'Volk', mehrzahl: 'Völker', eigen: true }]
const liste = [
  { wort: 'Ägypten', kategorie: 'ort' }, { wort: 'Abraham', kategorie: 'person' }, { wort: 'agapē' },
  { wort: 'Athen', kategorie: 'ort' }, { wort: 'Juden', kategorie: 'volk' }, { wort: 'Zion', kategorie: 'weg' },
]

test('Register-Art wird Kategorie', () => {
  assert.equal(kategorieAusRegisterArt('personen'), 'person')
  assert.equal(kategorieAusRegisterArt('orte'), 'ort')
  assert.equal(kategorieAusRegisterArt('allgemein'), null)
})

test('Anzahlen: fehlende und unbekannte Kategorie zählen als Begriff', () => {
  assert.deepEqual(anzahlen(liste, kat), { person: 1, ort: 2, begriff: 2, volk: 1, alle: 6 })
})

test('Liste: alphabetisch mit Ä wie A, Filter, nach Kategorie', () => {
  assert.deepEqual(lexikonListe(liste, { kategorien: kat }).map((e) => e.wort), ['Abraham', 'agapē', 'Ägypten', 'Athen', 'Juden', 'Zion'])
  assert.deepEqual(lexikonListe(liste, { kategorien: kat, wahl: 'ort' }).map((e) => e.wort), ['Ägypten', 'Athen'])
  assert.deepEqual(lexikonListe(liste, { kategorien: kat, wahl: 'begriff' }).map((e) => e.wort), ['agapē', 'Zion'])
  assert.deepEqual(lexikonListe(liste, { kategorien: kat, nachKategorie: true }).map((e) => e.wort),
    ['Abraham', 'Ägypten', 'Athen', 'agapē', 'Zion', 'Juden'])
})

test('Rang und Titel', () => {
  const rang = rangFunktion(kat)
  assert.equal(rang({ kategorie: 'volk' }), 3)
  assert.equal(rang({ kategorie: 'unbekannt' }), 2)
  assert.equal(kategorieTitel(kat, 'volk'), 'Völker')
  assert.equal(kategorieTitel(kat, 'nix'), 'Begriffe')
})
