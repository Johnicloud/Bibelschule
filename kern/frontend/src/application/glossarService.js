// Anwendungsschicht: Glossar. Kennt nur den "api"-Port, nicht HTTP.
export function createGlossarService(api) {
  return {
    eintraege: () => api.eintraege(),
    aehnlich: (begriffe) => api.aehnlich(begriffe),
    add: (eintrag) => api.add(eintrag),
    update: (id, eintrag) => api.update(id, eintrag),
    remove: (id) => api.remove(id),
    registerVerweisHinzufuegen: (eintragId, subjectId, registerId, registerEintragId, art = '') =>
      api.registerVerweisHinzufuegen(eintragId, subjectId, registerId, registerEintragId, art),
    kategorieSetzen: (id, kategorie) => api.kategorieSetzen(id, kategorie),
    kategorien: () => api.kategorien(),
    kategorieAnlegen: (name, mehrzahl) => api.kategorieAnlegen(name, mehrzahl),
    kategorieLoeschen: (schluessel) => api.kategorieLoeschen(schluessel),
    registerVerweisEntfernen: (eintragId, verweisId) => api.registerVerweisEntfernen(eintragId, verweisId),
  }
}
