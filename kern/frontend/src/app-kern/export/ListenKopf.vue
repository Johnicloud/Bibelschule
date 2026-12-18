<script setup>
// Fester Kopf über einer Liste (Eingabeformular, Werkzeugleiste): bleibt beim Scrollen oben stehen (sticky,
// unter `oben`, z. B. der Kopfleiste der App). Auf schmalen Bildschirmen meldet er `kompakt`, sobald er klebt –
// dann zeigt die App nur eine einzeilige Eingabe mit „+“ (`aufklappen`). Die eigene Höhe meldet er über
// v-model:hoehe, damit Sprünge und Gruppen-Überschriften darunter landen (ListenAnsicht `sticky-oben`).
//
//   <ListenKopf :oben="56" v-model:hoehe="kopfHoehe" class="-mx-4 px-4" v-slot="{ kompakt, aufklappen }"> … </ListenKopf>
//
// Wichtig: Der Kopf und die Liste müssen im selben Elternelement liegen (sticky wirkt nur innerhalb davon).
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

defineOptions({ inheritAttrs: false })
const props = defineProps({
  oben: { type: Number, default: 0 },          // px: Höhe dessen, was schon oben klebt (Kopfleiste der App)
  kompaktBis: { type: Number, default: 640 },  // px Fensterbreite, bis zu der der Kopf zusammenklappt
})
const hoehe = defineModel('hoehe', { type: Number, default: 0 })

const marke = ref(null)
const kopf = ref(null)
const festgeklebt = ref(false)
const schmal = ref(false)
const offen = ref(false)   // vom Nutzer aufgeklappt, solange er klebt
let beobachter = null
let groesse = null

function schmalPruefen() { schmal.value = window.innerWidth < props.kompaktBis }
const aufklappen = () => { offen.value = true }
const zuklappen = () => { offen.value = false }
watch(festgeklebt, (k) => { if (!k) offen.value = false })

onMounted(() => {
  schmalPruefen()
  window.addEventListener('resize', schmalPruefen)
  // Die Marke liegt direkt über dem Kopf: ist sie nach oben aus dem Bild (unter die Kopfleiste) gerutscht, klebt er.
  beobachter = new IntersectionObserver(([e]) => {
    festgeklebt.value = !e.isIntersecting && e.boundingClientRect.top < props.oben + 1
  }, { rootMargin: `-${props.oben + 1}px 0px 0px 0px` })
  beobachter.observe(marke.value)
  groesse = new ResizeObserver(() => { hoehe.value = Math.round(kopf.value?.getBoundingClientRect().height || 0) })
  groesse.observe(kopf.value)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', schmalPruefen)
  beobachter?.disconnect()
  groesse?.disconnect()
})
</script>

<template>
  <div ref="marke" aria-hidden="true" class="h-0" />
  <div ref="kopf" v-bind="$attrs" class="sticky z-[8] bg-backdrop" :style="{ top: `${oben}px` }">
    <slot :kompakt="festgeklebt && schmal && !offen" :festgeklebt="festgeklebt" :offen="offen"
      :aufklappen="aufklappen" :zuklappen="zuklappen" />
  </div>
</template>
