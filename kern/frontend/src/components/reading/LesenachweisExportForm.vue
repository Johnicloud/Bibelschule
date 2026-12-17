<script setup>
// Gemeinsames Formular „Als PDF exportieren“ für den Lesenachweis (eine Pensum-Karte und das ganze Fach).
// Vorname und Name getrennt, damit beim Zusammensetzen für die Vorlage („Name, Vorname“) nichts geraten werden
// muss (Doppelnamen, „von“ …). Die Reihenfolge fürs PDF bildet pdfcreatorService (nameVorname).
import { ref } from 'vue'
import { gemeinde as profilGemeinde, nachname as profilNachname, vorname as profilVorname } from '../../state/auth'

defineProps({
  laeuft: { type: Boolean, default: false },
  fehler: { type: String, default: '' },
})
const emit = defineEmits(['erzeugen', 'abbrechen'])

// Vorbelegt aus dem eigenen Profil (Konto-Seite), bleibt aber änderbar – kein Pflichtfeld.
const vorname = ref(profilVorname.value)
const nachname = ref(profilNachname.value)
const gemeinde = ref(profilGemeinde.value)

// Synchron weitergeben: der Empfänger muss das PDF-Fenster noch im Klick öffnen (siehe pdf.js).
function absenden() {
  emit('erzeugen', { vorname: vorname.value, nachname: nachname.value, gemeinde: gemeinde.value })
}
</script>

<template>
  <form class="grid gap-2 sm:grid-cols-3" @submit.prevent="absenden">
    <label class="grid min-w-0 gap-1 text-xs text-slate-500 dark:text-slate-400">Vorname
      <input v-model="vorname" class="input min-w-0" placeholder="optional" autocomplete="given-name" />
    </label>
    <label class="grid min-w-0 gap-1 text-xs text-slate-500 dark:text-slate-400">Name
      <input v-model="nachname" class="input min-w-0" placeholder="optional" autocomplete="family-name" />
    </label>
    <label class="grid min-w-0 gap-1 text-xs text-slate-500 dark:text-slate-400">Gemeinde
      <input v-model="gemeinde" class="input min-w-0" placeholder="optional" />
    </label>
    <div class="flex flex-wrap items-center gap-2 sm:col-span-3">
      <button class="btn btn-primary !py-1.5" :disabled="laeuft">{{ laeuft ? 'Erzeugt PDF …' : 'PDF erzeugen' }}</button>
      <button type="button" class="btn btn-ghost !py-1.5" @click="emit('abbrechen')">Abbrechen</button>
      <span v-if="fehler" class="ml-1 text-sm text-rose-600 dark:text-rose-400">{{ fehler }}</span>
    </div>
  </form>
</template>
