// Anwendungsschicht: Glossar. Kennt nur den "api"-Port, nicht HTTP.
export function createGlossarService(api) {
  return {
    eintraege: () => api.eintraege(),
    aehnlich: (begriffe) => api.aehnlich(begriffe),
    add: (eintrag) => api.add(eintrag),
    update: (id, eintrag) => api.update(id, eintrag),
    remove: (id) => api.remove(id),
    registerVerweisHinzufuegen: (eintragId, subjectId, registerId, registerEintragId) =>
      api.registerVerweisHinzufuegen(eintragId, subjectId, registerId, registerEintragId),
    registerVerweisEntfernen: (eintragId, verweisId) => api.registerVerweisEntfernen(eintragId, verweisId),
  }
}
