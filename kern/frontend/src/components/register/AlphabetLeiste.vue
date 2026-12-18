<script setup>
// Schmale A–Z-Leiste am rechten Rand wie im iOS-Adressbuch: Antippen springt, Wischen springt mit.
// Am Desktop springt man auch per Tastatur (siehe RegisterPanel).
// Buchstaben ohne Einträge sind blass; wer sie trifft, landet beim nächsten vorhandenen Buchstaben.
import { ref } from 'vue'
import { BUCHSTABEN } from '../../application/alphabet'

// hinweis: am Desktop getipptes Präfix, wird in derselben Blase gezeigt
const props = defineProps({ vorhanden: { type: Set, required: true }, hinweis: { type: String, default: '' } })
const emit = defineEmits(['springen'])

const leiste = ref(null)
const aktiv = ref('')
let zuletzt = ''

function buchstabeBei(clientY) {
  const r = leiste.value.getBoundingClientRect()
  const i = Math.floor(((clientY - r.top) / r.height) * BUCHSTABEN.length)
  return BUCHSTABEN[Math.min(BUCHSTABEN.length - 1, Math.max(0, i))]
}
function treffen(clientY, sanft) {
  const b = buchstabeBei(clientY)
  aktiv.value = b
  if (b === zuletzt) return
  zuletzt = b
  emit('springen', b, sanft)
}
function runter(ev) {
  ev.preventDefault()
  leiste.value.setPointerCapture?.(ev.pointerId)
  zuletzt = ''
  treffen(ev.clientY, false)
}
function ziehen(ev) { if (aktiv.value) treffen(ev.clientY, false) }
function los() { aktiv.value = ''; zuletzt = '' }
</script>

<template>
  <nav ref="leiste" aria-label="Zum Anfangsbuchstaben springen"
    class="fixed right-0 z-20 flex w-4 select-none flex-col items-stretch justify-between rounded-full py-1 text-center
      text-[10px] font-semibold leading-none sm:text-[11px]"
    :class="aktiv ? 'bg-slate-200/80 dark:bg-slate-700/80' : ''"
    style="top: 4.25rem; bottom: calc(6rem + env(safe-area-inset-bottom, 0px)); touch-action: none; max-height: 34rem"
    @pointerdown="runter" @pointermove="ziehen" @pointerup="los" @pointercancel="los" @lostpointercapture="los">
    <span v-for="b in BUCHSTABEN" :key="b" class="flex min-h-0 flex-1 cursor-pointer items-center justify-center"
      :class="props.vorhanden.has(b) ? 'text-primary' : 'text-slate-300 dark:text-slate-600'">{{ b }}</span>
  </nav>
  <div v-if="aktiv || props.hinweis" aria-hidden="true"
    class="pointer-events-none fixed left-1/2 top-1/2 z-30 grid h-16 -translate-x-1/2 -translate-y-1/2 place-items-center
      min-w-16 rounded-2xl bg-slate-900/75 px-3 text-3xl font-bold text-white">
    {{ aktiv || props.hinweis }}
  </div>
</template>
