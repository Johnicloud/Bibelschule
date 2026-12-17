<script setup>
// Gemeinsame Anzeige für Karteikarten-Text (Vorder- und Rückseite), auch für Lexikon und Notizen nutzbar:
// Zeilen mit „- “, „. “, „• “, „* “ werden eine Liste mit •, Zeilen mit „1. “, „2. “ eine nummerierte Liste.
// Kein v-html – alle Texte gehen durch Vue-Interpolation und sind damit escaped.
// `zentriert`: für mittig gesetzte Karten (Lernen); die Liste steht dann als Block in der Mitte, Punkte linksbündig.
import { computed } from 'vue'
import { zerlegeKartentext } from '../../domain/kartentext'

const props = defineProps({ text: { type: String, default: '' }, zentriert: Boolean })
const bloecke = computed(() => zerlegeKartentext(props.text))
const listenKlasse = computed(() => (props.zentriert ? 'mx-auto w-fit max-w-full text-left' : ''))
</script>

<template>
  <span class="block break-words">
    <template v-for="(b, n) in bloecke" :key="n">
      <span v-if="b.art === 'text'" class="block whitespace-pre-line">{{ b.zeilen.join('\n') }}</span>
      <ul v-else-if="b.art === 'punkte'" class="my-1 list-disc space-y-0.5 pl-6 marker:text-current" :class="listenKlasse">
        <li v-for="(p, k) in b.punkte" :key="k">{{ p }}</li>
      </ul>
      <ol v-else class="my-1 list-decimal space-y-0.5 pl-7" :class="listenKlasse" :start="b.start">
        <li v-for="(p, k) in b.punkte" :key="k">{{ p }}</li>
      </ol>
    </template>
  </span>
</template>
