// Ausgehender Adapter: Register-Dienst (über den Kern: /api/register).
import { createCall } from './http'
import { loggedIn } from '../state/auth'

export function createRegisterApi(base = '/api/register') {
  const call = createCall(base)
  const query = (params) => '?' + new URLSearchParams(params).toString()
  return {
    registers: (subjectId) => call('GET', '/registers' + query({ subject_id: subjectId })),
    createRegister: (subjectId, name, art) => call('POST', '/registers', { subject_id: subjectId, name, art }),
    renameRegister: (id, name, art) => call('PUT', `/registers/${id}`, { name, art }),
    entriesOfSubject: (subjectId) => call('GET', '/entries' + query({ subject_id: subjectId })),
    // Steckbrief (Personenregister), Modell siehe register/STECKBRIEF.md
    felder: (subjectId, bereich = 'personen') => call('GET', '/steckbrief/felder' + query({ subject_id: subjectId, bereich })),
    createFeld: (feld) => call('POST', '/steckbrief/felder', feld),
    updateFeld: (id, aenderung) => call('PUT', `/steckbrief/felder/${id}`, aenderung),
    deleteFeld: (id, bestaetigt = false) => call('DELETE', `/steckbrief/felder/${id}` + query({ bestaetigt })),
    reihenfolge: (subjectId, ids) => call('PUT', '/steckbrief/reihenfolge', { subject_id: subjectId, ids }),
    gruppen: (subjectId, bereich = 'personen') => call('GET', '/steckbrief/gruppen' + query({ subject_id: subjectId, bereich })),
    createGruppe: (subjectId, name, bereich = 'personen') => call('POST', '/steckbrief/gruppen', { subject_id: subjectId, name, bereich }),
    renameGruppe: (id, name) => call('PUT', `/steckbrief/gruppen/${id}`, { name }),
    deleteGruppe: (id) => call('DELETE', `/steckbrief/gruppen/${id}`),
    steckbrief: (entryId) => call('GET', `/entries/${entryId}/steckbrief`),
    setWerte: (entryId, werte) => call('PUT', `/entries/${entryId}/steckbrief`, { werte }),
    setGruppen: (entryId, gruppen) => call('PUT', `/entries/${entryId}/gruppen`, { gruppen }),
    // Beziehungen zwischen Personen, Modell siehe register/BEZIEHUNGEN.md
    beziehungsarten: (subjectId) => call('GET', '/beziehungsarten' + query({ subject_id: subjectId })),
    createBeziehungsart: (art) => call('POST', '/beziehungsarten', art),
    deleteBeziehungsart: (id, bestaetigt = false) => call('DELETE', `/beziehungsarten/${id}` + query({ bestaetigt })),
    beziehungen: (entryId) => call('GET', `/entries/${entryId}/beziehungen`),
    createBeziehung: (b) => call('POST', '/beziehungen', b),
    updateBeziehung: (id, b) => call('PUT', `/beziehungen/${id}`, b),
    deleteBeziehung: (id) => call('DELETE', `/beziehungen/${id}`),
    setGeschlecht: (entryId, geschlecht) => call('PUT', `/entries/${entryId}/geschlecht`, { geschlecht }),
    beziehungsTexte: (subjectId) => call('GET', '/beziehungen' + query({ subject_id: subjectId })),
    lexikonVorschlaege: (ids) => call('POST', '/lexikon-vorschlaege', { ids }),
    deleteRegister: (id) => call('DELETE', `/registers/${id}`),
    entries: (registerId, sort = 'name') => call('GET', '/entries' + query({ register_id: registerId, sort })),
    passages: (registerId) => call('GET', '/passages' + query({ register_id: registerId })),
    addEntry: (entry) => call('POST', '/entries', entry),
    updateEntry: (id, entry) => call('PUT', `/entries/${id}`, entry),
    deleteEntry: (id) => call('DELETE', `/entries/${id}`),
    setLocation: (id, lat, lon) => call('PUT', `/entries/${id}/location`, { lat, lon }),
    // Export (CSV oder Text) eines Registers, mit derselben Sortierung wie die Anzeige. Als Blob statt als
    // einfacher <a href>-Link, damit eine abgelaufene Sitzung nicht als kaputte Datei heruntergeladen wird,
    // sondern wie jeder andere Aufruf zur Anmeldeseite zurückführt.
    exportieren: async (registerId, { sort = 'name', format = 'csv' } = {}) => {
      const res = await fetch(`${base}/export` + query({ register_id: registerId, sort, format }))
      if (res.status === 401) loggedIn.value = false
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(typeof err.detail === 'string' ? err.detail : 'Etwas ist schiefgelaufen.')
      }
      return res.blob()
    },
  }
}
