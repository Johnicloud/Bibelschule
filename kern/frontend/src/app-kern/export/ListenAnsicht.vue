<script setup>
// Zeigt Einträge als Liste oder als Kacheln. Den Inhalt eines Eintrags liefert die App über den Slot
// `eintrag` ({ eintrag, ansicht, index }); so bleiben Aktionen (Stift, X …) in beiden Ansichten gleich.
//
//   <ListenAnsicht :eintraege="zeilen" :ansicht="ansicht" schluessel="id">
//     <template #eintrag="{ eintrag, ansicht }"> … </template>
//   </ListenAnsicht>
//
// Gruppieren nach: `gruppe` liefert je Eintrag einen Schlüssel (z. B. Anfangsbuchstabe, „1Mo 12“). Aufeinander-
// folgende Einträge mit gleichem Schlüssel bilden eine Gruppe; jede Gruppe beginnt in einer neuen Zeile und hat
// eine kleine Überschrift, die beim Scrollen oben stehen bleibt (unter `stickyOben`, z. B. Kopfleiste + Formular).
import { computed } from 'vue'

const props = defineProps({
  eintraege: { type: Array, required: true },
  ansicht: { type: String, default: 'liste' },
  schluessel: { type: [String, Function], default: 'id' }, // Feldname oder (eintrag) => key
  kachelBreite: { type: String, default: '150px' },         // Mindestbreite einer Kachel; 375 px -> 2 Spalten
  listeKlasse: { type: String, default: 'grid gap-2' },     // Liste: eine Spalte, kompakt
  eintragKlasse: { type: [String, Array, Object, Function], default: '' }, // Klasse je <li>, auch (eintrag) => …
  eintragRef: { type: Function, default: null },            // (el, eintrag) – z. B. für Sprungleisten
  gruppe: { type: Function, default: null },                // (eintrag) => Gruppenschlüssel; null = keine Gruppen
  gruppenTitel: { type: Function, default: (k) => k },      // (schluessel, ersterEintrag) => Überschrift
  gruppeRef: { type: Function, default: null },             // (el, schluessel) – Sprungziel je Gruppe
  stickyOben: { type: String, default: '0px' },             // Höhe des festen Bereichs darüber (CSS-Länge)
})

const key = (s, e, i) => (typeof s === 'function' ? s(e) : e?.[s] ?? i)
const klasse = (k, e) => (typeof k === 'function' ? k(e) : k)

const gruppen = computed(() => {
  if (!props.gruppe) return [{ schluessel: '', eintraege: props.eintraege, start: 0 }]
  const liste = []
  props.eintraege.forEach((e, i) => {
    const k = props.gruppe(e)
    const letzte = liste[liste.length - 1]
    if (letzte && letzte.schluessel === k) letzte.eintraege.push(e)
    else liste.push({ schluessel: k, eintraege: [e], start: i })
  })
  return liste
})
const kacheln = computed(() => props.ansicht === 'kacheln')
const rasterStil = computed(() => (kacheln.value
  ? { gridTemplateColumns: `repeat(auto-fill, minmax(min(${props.kachelBreite}, 100%), 1fr))` } : {}))
// Sprung zu einem Eintrag: landet unter dem festen Bereich und (bei Gruppen) unter der Gruppen-Überschrift
const eintragStil = computed(() => ({ scrollMarginTop: `calc(${props.stickyOben} + ${props.gruppe ? '2.5rem' : '0.5rem'})` }))
</script>

<template>
  <div :class="gruppe ? 'grid gap-3' : ''">
    <section v-for="g in gruppen" :key="g.schluessel">
      <h3 v-if="gruppe" :ref="gruppeRef ? (el) => gruppeRef(el, g.schluessel) : undefined"
        class="sticky z-[5] -mx-1 mb-1.5 bg-backdrop px-1 py-1 text-xs font-semibold uppercase tracking-wide text-primary"
        :style="{ top: stickyOben, scrollMarginTop: stickyOben }">
        {{ gruppenTitel(g.schluessel, g.eintraege[0]) }}
      </h3>
      <ul :class="kacheln ? 'grid gap-2' : listeKlasse" :style="rasterStil">
        <li v-for="(e, i) in g.eintraege" :key="key(schluessel, e, g.start + i)"
          :ref="eintragRef ? (el) => eintragRef(el, e) : undefined" :class="klasse(eintragKlasse, e)" :style="eintragStil">
          <slot name="eintrag" :eintrag="e" :ansicht="ansicht" :index="g.start + i" />
        </li>
      </ul>
    </section>
  </div>
</template>
