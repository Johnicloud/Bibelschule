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
  kompakt: { type: Boolean, default: false },   // eine Zeile: Export nur als Symbol (z. B. ListenKopf kompakt)
})
const ansicht = defineModel('ansicht', { type: String, default: 'liste' })
const WAHL = [
  { id: 'liste', text: 'Liste' },
  { id: 'kacheln', text: 'Kacheln' },
]
</script>

<template>
  <div class="flex items-center gap-2" :class="kompakt ? 'flex-nowrap' : 'flex-wrap'">
    <div class="flex items-center gap-2" :class="kompakt ? 'min-w-0 flex-1' : 'flex-auto flex-wrap'"><slot /></div>
    <div class="ml-auto flex items-center gap-2" :class="kompakt ? 'shrink-0' : 'flex-wrap'">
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
      <ExportMenue v-if="exportieren" v-bind="exportieren" :nur-symbol="kompakt" />
    </div>
  </div>
</template>
