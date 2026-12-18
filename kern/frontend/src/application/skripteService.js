// Anwendungsschicht: Skripte.
export function createSkripteService(api) {
  return {
    // Dateien eines Fachs, aus denen sich Fragen lesen lassen (PDF, Word, Pages, Text, Bild …)
    dateienMitFragen: async (subjectId) => (await api.list(subjectId)).filter((s) => s.kann_fragen),
    dateien: (subjectId) => api.list(subjectId),
    // Fachübergreifende Übersicht (SkripteView): alle Dateien aller Fächer.
    alle: () => api.alle(),
    seitenGesamt: async (skriptId) => (await api.qualitaet(skriptId)).seiten_gesamt,
    karten: (skriptId) => api.karten(skriptId),
    loeschen: (skriptId) => api.loeschen(skriptId),
    hochladen: (subjectId, datei) => api.hochladen(subjectId, datei),
    dateiUrl: (skriptId) => api.dateiUrl(skriptId),
  }
}
