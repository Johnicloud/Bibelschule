<script setup>
// Zeigt Einträge als Liste oder als Kacheln. Den Inhalt eines Eintrags liefert die App über den Slot
// `eintrag` ({ eintrag, ansicht, index }); so bleiben Aktionen (Stift, X …) in beiden Ansichten gleich.
//
//   <ListenAnsicht :eintraege="zeilen" :ansicht="ansicht" schluessel="id">
//     <template #eintrag="{ eintrag, ansicht }"> … </template>
//   </ListenAnsicht>
defineProps({
  eintraege: { type: Array, required: true },
  ansicht: { type: String, default: 'liste' },
  schluessel: { type: [String, Function], default: 'id' }, // Feldname oder (eintrag) => key
  kachelBreite: { type: String, default: '150px' },         // Mindestbreite einer Kachel; 375 px -> 2 Spalten
  listeKlasse: { type: String, default: 'grid gap-2' },     // Liste: eine Spalte, kompakt
  eintragKlasse: { type: [String, Array, Object, Function], default: '' }, // Klasse je <li>, auch (eintrag) => …
  eintragRef: { type: Function, default: null },            // (el, eintrag) – z. B. für Sprungleisten
})

const key = (s, e, i) => (typeof s === 'function' ? s(e) : e?.[s] ?? i)
const klasse = (k, e) => (typeof k === 'function' ? k(e) : k)
</script>

<template>
  <ul v-if="ansicht === 'kacheln'" class="grid gap-2"
    :style="{ gridTemplateColumns: `repeat(auto-fill, minmax(min(${kachelBreite}, 100%), 1fr))` }">
    <li v-for="(e, i) in eintraege" :key="key(schluessel, e, i)" :ref="eintragRef ? (el) => eintragRef(el, e) : undefined"
      :class="klasse(eintragKlasse, e)">
      <slot name="eintrag" :eintrag="e" :ansicht="ansicht" :index="i" />
    </li>
  </ul>
  <ul v-else :class="listeKlasse">
    <li v-for="(e, i) in eintraege" :key="key(schluessel, e, i)" :ref="eintragRef ? (el) => eintragRef(el, e) : undefined"
      :class="klasse(eintragKlasse, e)">
      <slot name="eintrag" :eintrag="e" :ansicht="ansicht" :index="i" />
    </li>
  </ul>
</template>
