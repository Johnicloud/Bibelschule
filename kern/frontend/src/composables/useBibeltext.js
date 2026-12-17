// Die EINE Schnittstelle der Oberfläche zum Bibeltext (Projektregel: greift mehr als eine Stelle auf etwas zu,
// geht sie über eine Schnittstelle). Jede Ansicht, die Bibeltext zeigt, sucht oder eine Stelle öffnet, nutzt nur
// dieses Composable – nie den Bibel-Dienst direkt. Woher der Text kommt (heute: aus der Schlachter-PDF gelesen,
// später z. B. eine Textdatei), entscheidet allein der Dienst `bibel` (BIBELTEXT_QUELLE), hier ändert sich nichts.
//
//   const { nachschlagen, kapitel, suche, buecher, oeffneBibelstelle } = useBibeltext()
//
// Formen der Antworten (stabil):
//   nachschlagen('Joh 3,16-18') / kapitel('Joh', 3) ->
//     { buch, name, kapitel, kapitel_gesamt, quelle, markiert, bereich: {von, bis} | null,
//       verse: [{ id, vers, text, ueberschrift?, parallelstellen?: ['Mt 5,3', …] }] }
//   suche('Gnade') -> [{ stelle, buch, name, kapitel, vers, kontext }]   (ganze Bibel, ohne Grenze)
//   buecher()      -> [{ index, short, name, kapitel_gesamt }]
//   oeffneBibelstelle('1Mo 12,1-3') öffnet den gemeinsamen Leser (BibeltextHost in App.vue) über allem.
import { inject, readonly, ref } from 'vue'

const offeneStelle = ref('')
let buecherVersprechen = null

export function useBibeltext() {
  const dienst = inject('bibel')
  if (!dienst) throw new Error('useBibeltext: Bibel-Dienst fehlt (main.js stellt ihn als "bibel" bereit).')
  return {
    nachschlagen: (text) => dienst.nachschlagen(text),
    kapitel: (buch, nummer) => dienst.kapitel(buch, nummer),
    suche: (wort) => dienst.suche(wort),
    buecher() {
      if (!buecherVersprechen) {
        buecherVersprechen = dienst.index()
          .then((i) => i.buecher.map(({ index, short, name, kapitel_gesamt }) => ({ index, short, name, kapitel_gesamt })))
          .catch((e) => { buecherVersprechen = null; throw e })
      }
      return buecherVersprechen
    },
    // Nur noch als kleiner Zusatz („PDF-Seite öffnen“), der Text kommt immer über nachschlagen/kapitel.
    async pdfSeiteUrl(text) { return dienst.dateiUrl((await dienst.stelle(text)).seite) },
    pdfUrl: () => dienst.dateiUrl(),
    oeffneBibelstelle(text) { offeneStelle.value = (text || '').trim() },
    schliesseBibelstelle() { offeneStelle.value = '' },
    offeneStelle: readonly(offeneStelle),
  }
}
