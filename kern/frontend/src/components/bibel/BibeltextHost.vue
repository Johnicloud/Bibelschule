<script setup>
// Hängt den EINEN gemeinsamen Bibeltext-Leser ein (einmal in App.vue). Jede Ansicht öffnet ihn nur über
// useBibeltext().oeffneBibelstelle('Joh 3,16') – keine eigene Dialog-Instanz, kein eigener Zustand je Ansicht.
import BibelstelleDialog from './BibelstelleDialog.vue'
import { useBibeltext } from '../../composables/useBibeltext'

const { offeneStelle, schliesseBibelstelle } = useBibeltext()
</script>

<template>
  <BibelstelleDialog v-if="offeneStelle" :text="offeneStelle" @schliessen="schliesseBibelstelle" />
</template>
