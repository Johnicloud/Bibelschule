// Ausgehender Adapter: Glossar-Dienst (über den Kern: /api/glossar).
import { createCall } from './http'

export function createGlossarApi(base = '/api/glossar') {
  const call = createCall(base)
  return {
    eintraege: () => call('GET', '/eintraege'),
    // Duplikat-Suche: begriffe = [{ name, subject_id, register_id, eintrag_id }] -> je Begriff eine Trefferliste
    aehnlich: (begriffe) => call('POST', '/eintraege/aehnlich', { begriffe }),
    add: (eintrag) => call('POST', '/eintraege', eintrag),
    update: (id, eintrag) => call('PUT', `/eintraege/${id}`, eintrag),
    remove: (id) => call('DELETE', `/eintraege/${id}`),
    // art = Art des Registers (personen/orte): setzt die Kategorie, solange der Eintrag noch „Begriff“ ist
    registerVerweisHinzufuegen: (eintragId, subjectId, registerId, registerEintragId, art = '') =>
      call('POST', `/eintraege/${eintragId}/register-verweise`, { subject_id: subjectId, register_id: registerId, eintrag_id: registerEintragId, art }),
    kategorieSetzen: (id, kategorie) => call('PUT', `/eintraege/${id}/kategorie`, { kategorie }),
    kategorien: () => call('GET', '/kategorien'),
    kategorieAnlegen: (name, mehrzahl = '') => call('POST', '/kategorien', { name, mehrzahl }),
    kategorieLoeschen: (schluessel) => call('DELETE', `/kategorien/${encodeURIComponent(schluessel)}`),
    registerVerweisEntfernen: (eintragId, verweisId) => call('DELETE', `/eintraege/${eintragId}/register-verweise/${verweisId}`),
  }
}
