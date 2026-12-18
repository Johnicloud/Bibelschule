<script setup>
// Kleine Strich-Symbole (24er-Raster, currentColor) für Werkzeugleiste und Export-Menü.
// Eigene Datei statt App-Symbolen, damit der Baustein in jeder App ohne weitere Abhängigkeit läuft.
defineProps({ name: { type: String, required: true } })
const PFADE = {
  liste: ['M8 6h13', 'M8 12h13', 'M8 18h13', 'M3.5 6h.01', 'M3.5 12h.01', 'M3.5 18h.01'],
  kacheln: ['M4 4h6v6H4z', 'M14 4h6v6h-6z', 'M4 14h6v6H4z', 'M14 14h6v6h-6z'],
  export: ['M12 3v12', 'M7 10l5 5 5-5', 'M5 21h14'],
  drucker: ['M6 9V3h12v6', 'M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2', 'M6 14h12v7H6z'],
  pdf: ['M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z', 'M14 3v6h6', 'M8 13h8', 'M8 17h5'],
  tabelle: ['M3 5h18v14H3z', 'M3 10h18', 'M3 15h18', 'M9 5v14'],
  text: ['M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z', 'M14 3v6h6', 'M8 13h6', 'M8 17h8'],
  kopieren: ['M9 9h11v11H9z', 'M5 15H4V4h11v1'],
}
</script>

<template>
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"
    stroke-linejoin="round" class="h-[18px] w-[18px]" aria-hidden="true">
    <path v-for="d in PFADE[name]" :key="d" :d="d" />
  </svg>
</template>
