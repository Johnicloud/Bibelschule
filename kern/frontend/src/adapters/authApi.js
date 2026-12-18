// Ausgehender Adapter: Anmeldung beim Kern (Sitzung läuft über ein httpOnly-Cookie, kein Token im JS).
import { createCall } from './http'

export function createAuthApi(base = '/api') {
  const call = createCall(base)
  return {
    me: () => call('GET', '/me'),
    info: () => call('GET', '/anmelden/info'),
    frisch: () => call('POST', '/anmelden/frisch'),
    login: (username, password, code) => call('POST', '/login', { username, password, code: code || null }),
    logout: () => call('POST', '/logout'),
    changePassword: (oldPassword, newPassword) =>
      call('PUT', '/me/password', { old_password: oldPassword, new_password: newPassword }),
    updateProfile: (vorname, nachname, gemeinde) => call('PUT', '/me', { vorname, nachname, gemeinde }),
    accounts: () => call('GET', '/accounts'),
    createAccount: (username, password, isAdmin) => call('POST', '/accounts', { username, password, is_admin: isAdmin }),
    setAdmin: (username, isAdmin) => call('PUT', `/accounts/${encodeURIComponent(username)}/admin`, { is_admin: isAdmin }),
    resetPassword: (username) => call('POST', `/accounts/${encodeURIComponent(username)}/reset-password`),
    zweiFaktorBeginnen: () => call('POST', '/me/zwei-faktor/beginnen'),
    zweiFaktorBestaetigen: (code) => call('POST', '/me/zwei-faktor/bestaetigen', { code }),
    zweiFaktorAus: (password, code) => call('POST', '/me/zwei-faktor/aus', { password, code }),
    zweiFaktorZuruecksetzen: (username) => call('POST', `/accounts/${encodeURIComponent(username)}/zwei-faktor-zuruecksetzen`),
  }
}
