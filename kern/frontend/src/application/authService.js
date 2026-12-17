// Anwendungsschicht: Anmeldung. Kennt nur den "api"-Port, nicht HTTP.
export function createAuthService(api) {
  return {
    me: () => api.me(),
    info: () => api.info(),
    // Vor einer heiklen Aktion ohne eigenen Server-Weg (z. B. Zusammenführen im Lexikon): fragt bei Bedarf neu.
    frisch: () => api.frisch(),
    anmeldenUrl: (ziel = '/') => '/api/anmelden?ziel=' + encodeURIComponent(ziel),
    login: (username, password, code) => api.login(username.trim(), password, (code || '').trim() || null),
    logout: () => api.logout(),
    changePassword: (oldPassword, newPassword) => api.changePassword(oldPassword, newPassword),
    updateProfile: (vorname, nachname, gemeinde) =>
      api.updateProfile((vorname || '').trim(), (nachname || '').trim(), (gemeinde || '').trim()),
    accounts: () => api.accounts(),
    createAccount: (username, password, isAdmin) => api.createAccount(username.trim(), password, isAdmin),
    setAdmin: (username, isAdmin) => api.setAdmin(username, isAdmin),
    resetPassword: (username) => api.resetPassword(username),
    zweiFaktorBeginnen: () => api.zweiFaktorBeginnen(),
    zweiFaktorBestaetigen: (code) => api.zweiFaktorBestaetigen((code || '').trim()),
    zweiFaktorAus: (password, code) => api.zweiFaktorAus(password, (code || '').trim()),
    zweiFaktorZuruecksetzen: (username) => api.zweiFaktorZuruecksetzen(username),
  }
}
