// Gemeinsamer HTTP-Aufruf aller Adapter.
import { loggedIn } from '../state/auth'

export function bestaetigungHolen() {
  if (!window.confirm('Zur Sicherheit bitte kurz bestätigen (Face ID, Passkey oder Code). Danach die Aktion noch einmal antippen.')) return
  sessionStorage.setItem('bestaetigung', '1')
  window.location.assign('/api/anmelden/bestaetigen?ziel=' + encodeURIComponent('/?bestaetigt=1'))
}

export function createCall(base) {
  return async function call(method, path, body) {
    const res = await fetch(base + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
    if (res.status === 401) loggedIn.value = false   // Sitzung fehlt/abgelaufen: überall zurück zum Login
    if (!res.ok) {
      const err = await res.json().catch(() => ({}))
      // Heikle Aktion (Kern: application/heikel.py), letzte Anmeldung älter als 5 Minuten: Authentik fragt neu
      // (Passkey oder Passwort + Code), danach geht es auf derselben Seite weiter (App.vue merkt sich die Ansicht).
      if (res.status === 403 && err.bestaetigen) bestaetigungHolen()
      const fehler = new Error(typeof err.detail === 'string' ? err.detail : 'Etwas ist schiefgelaufen.')
      fehler.zweiterFaktor = Boolean(err.zweiter_faktor)   // Anmeldung: Passwort ok, jetzt den App-Code abfragen
      throw fehler
    }
    return res.status === 204 ? null : res.json()
  }
}
