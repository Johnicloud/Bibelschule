import { createCall } from './http'
import { loggedIn } from '../state/auth'

// Ausgehender Adapter: Skripte-Dienst (über den Kern: /api/skripte). Hier nur, was andere Ansichten brauchen:
// die Dateien eines Fachs und die daraus lesbaren Karten (Fragenliste oder Druckbogen).
export function createSkripteApi(base = '/api/skripte') {
  const call = createCall(base)
  return {
    list: (subjectId) => call('GET', `/skripte?subject_id=${encodeURIComponent(subjectId)}`),
    alle: () => call('GET', '/skripte'),
    qualitaet: (skriptId) => call('GET', `/skripte/${skriptId}/qualitaet`),
    karten: (skriptId) => call('GET', `/skripte/${skriptId}/karten`),
    loeschen: (skriptId) => call('DELETE', `/skripte/${skriptId}`),
    dateiUrl: (skriptId) => `${base}/skripte/${skriptId}/datei`,
    async hochladen(subjectId, datei) {
      const form = new FormData()
      form.append('subject_id', subjectId)
      form.append('datei', datei)
      const res = await fetch(`${base}/skripte`, { method: 'POST', body: form })
      if (res.status === 401) loggedIn.value = false
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(typeof err.detail === 'string' ? err.detail : 'Etwas ist schiefgelaufen.')
      }
      return res.json()
    },
  }
}
