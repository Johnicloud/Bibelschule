<script setup>
// Werkzeugleiste oben an einer Liste: links eigener Inhalt der App (Anzahl, Sortierung, Filter, …),
// rechts Umschalter Liste/Kacheln und „Exportieren“. Bricht bei schmalen Bildschirmen um.
//
//   <ListenWerkzeug v-model:ansicht="ansicht" :exportieren="{ app, liste, titel, spalten, zeilen }">
//     <span class="mr-auto">12 Einträge</span>
//   </ListenWerkzeug>
import ExportMenue from './ExportMenue.vue'
import ListenSymbol from './ListenSymbol.vue'

defineProps({
  // Props für ExportMenue (app, liste, titel, untertitel, spalten, zeilen, merkSchluessel, formate, serverCsv).
  // null = kein Export-Knopf.
  exportieren: { type: Object, default: null },
  umschalter: { type: Boolean, default: true }, // false = kein Liste/Kacheln-Umschalter
})
const ansicht = defineModel('ansicht', { type: String, default: 'liste' })
const WAHL = [
  { id: 'liste', text: 'Liste' },
  { id: 'kacheln', text: 'Kacheln' },
]
</script>

<template>
  <div class="flex flex-wrap items-center gap-2">
    <div class="flex flex-auto flex-wrap items-center gap-2"><slot /></div>
    <div class="ml-auto flex flex-wrap items-center gap-2">
      <div v-if="umschalter" role="radiogroup" aria-label="Ansicht"
        class="inline-flex rounded-xl border border-highlight bg-theme p-0.5">
        <button v-for="w in WAHL" :key="w.id" type="button" role="radio" :aria-checked="ansicht === w.id"
          :title="w.text" :aria-label="w.text"
          class="grid h-9 w-10 place-items-center rounded-[10px] transition"
          :class="ansicht === w.id ? 'bg-primary text-white' : 'opacity-70 hover:bg-backdrop hover:opacity-100'"
          @click="ansicht = w.id">
          <ListenSymbol :name="w.id" />
        </button>
      </div>
      <ExportMenue v-if="exportieren" v-bind="exportieren" />
    </div>
  </div>
</template>
