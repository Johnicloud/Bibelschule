// Merkt sich Einstellungen einer Liste je Gerät (localStorage). Gesperrter Speicher (privates Fenster,
// Lockdown-Modus) ist kein Fehler: dann gilt die Voreinstellung und nichts wird gespeichert.
import { ref, watch } from 'vue'

const PRAEFIX = 'app-kern.liste.'

function lesen(schluessel) {
  try { return JSON.parse(localStorage.getItem(PRAEFIX + schluessel) ?? 'null') } catch { return null }
}
function schreiben(schluessel, wert) {
  try { localStorage.setItem(PRAEFIX + schluessel, JSON.stringify(wert)) } catch { /* Speicher gesperrt */ }
}

/** Ein ref, der seinen Wert unter `schluessel` speichert. `pruefen(wert)` verwirft alte/ungültige Werte. */
export function useMerker(schluessel, standard, pruefen = () => true) {
  const gemerkt = lesen(schluessel)
  const wert = ref(gemerkt != null && pruefen(gemerkt) ? gemerkt : standard)
  watch(wert, (w) => schreiben(schluessel, w), { deep: true })
  return wert
}

/** Ansicht einer Liste: 'liste' oder 'kacheln', je Liste und Gerät gespeichert. */
export function useAnsicht(liste, standard = 'liste') {
  return useMerker(`${liste}.ansicht`, standard, (w) => w === 'liste' || w === 'kacheln')
}
