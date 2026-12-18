// Anwendungsschicht: Kommentare. Kennt nur den "api"-Port, nicht HTTP.
export function createKommentareService(api) {
  return {
    quellen: () => api.quellen(),
    quelleAnlegen: (quelle) => api.quelleAnlegen(quelle),
    quelleLoeschen: (id) => api.quelleLoeschen(id),
    eintraegeZuQuelle: (quelleId) => api.eintraegeZuQuelle(quelleId),
    inhaltsverzeichnis: () => api.inhaltsverzeichnis(),
    zuStelle: (buch, kapitel, vers) => api.zuStelle(buch, kapitel, vers),
    zuKapitel: (buch, kapitel) => api.zuKapitel(buch, kapitel),
    eintraegeVorschau: (buch, text) => api.eintraegeVorschau(buch, text),
    eintragAnlegen: (eintrag) => api.eintragAnlegen(eintrag),
    eintragLoeschen: (id) => api.eintragLoeschen(id),
    matthewHenryImportieren: (buecher) => api.matthewHenryImportieren(buecher),
  }
}
