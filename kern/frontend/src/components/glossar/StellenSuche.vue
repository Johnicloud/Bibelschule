<script setup>
// „Stellen suchen“ zu einem Lexikon-Eintrag: sucht den Begriff in der ganzen Bibel über die gemeinsame
// Bibeltext-Schnittstelle (dieselbe Suche wie die Konkordanz, keine zweite) und zeigt je Treffer genau eine
// Zeile: Stelle, dann der Versausschnitt mit markiertem Wort. Antippen öffnet den gemeinsamen Bibel-Leser,
// „+“ übernimmt die Stelle in den Eintrag.
import { computed, onMounted, ref, watch } from 'vue'
import { useBibeltext } from '../../composables/useBibeltext'

const props = defineProps({
  eintrag: { type: Object, required: true },   // { wort, transliteration, stellen: ['Joh.3.16', …] }
  speichert: { type: Boolean, default: false },
})
const emit = defineEmits(['uebernehmen', 'schliessen'])
const { suche, oeffneBibelstelle } = useBibeltext()

const SCHRITT = 100
// Varianten aus dem Eintrag selbst: Transliteration und Klammer-/Schrägstrich-Teile, z. B. „Paulus (Saulus)“.
function teile(text) {
  return (text || '').split(/[()/,;]| oder /).map((s) => s.trim()).filter((s) => s.length >= 2)
}
const hauptwort = computed(() => teile(props.eintrag.wort)[0] || props.eintrag.wort.trim())
const varianten = computed(() => {
  const alle = [...teile(props.eintrag.wort), ...teile(props.eintrag.transliteration)]
  const klein = hauptwort.value.toLowerCase()
  return [...new Set(alle.filter((v) => v.toLowerCase() !== klein && /^[\p{L} ]+$/u.test(v)))]
})

const mitVarianten = ref(false)
const auchLaengere = ref(false)   // aus: „Saul“ findet Saul, Sauls – aber nicht Saulus
const laedt = ref(false)
const fehler = ref('')
const roh = ref([])               // alle Treffer der Teilwort-Suche, je Vers einmal
const sichtbar = ref(SCHRITT)
const buchFilter = ref('')

const woerter = computed(() => [hauptwort.value, ...(mitVarianten.value ? varianten.value : [])])
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
// Ganzes Wort mit üblichen Endungen (Saul -> Sauls, Jakob -> Jakobs, Kanaan -> Kanaans/Kanaaniter nur mit Schalter)
const muster = computed(() => {
  const alt = woerter.value.map(esc).join('|')
  return auchLaengere.value
    ? new RegExp(`(${alt})\\p{L}*`, 'giu')
    : new RegExp(`(?<!\\p{L})(${alt})(s|es|en|n|e)?(?!\\p{L})`, 'giu')
})

async function laden() {
  laedt.value = true
  fehler.value = ''
  sichtbar.value = SCHRITT
  buchFilter.value = ''
  try {
    const ergebnisse = await Promise.all(woerter.value.map((w) => suche(w)))
    const gesehen = new Map()
    for (const t of ergebnisse.flat()) if (!gesehen.has(t.stelle)) gesehen.set(t.stelle, t)
    roh.value = [...gesehen.values()]
  } catch (e) { fehler.value = e.message; roh.value = [] }
  finally { laedt.value = false }
}
watch(mitVarianten, laden)
onMounted(laden)

// Reihenfolge wie in der Bibel: die Suche liefert je Wort in Bibelreihenfolge; beim Mischen mehrerer
// Wörter nach erster Fundposition der Bücher und dann Kapitel/Vers sortieren.
const treffer = computed(() => {
  const re = muster.value
  const buchRang = new Map()
  roh.value.forEach((t, i) => { if (!buchRang.has(t.buch)) buchRang.set(t.buch, i) })
  return roh.value
    .filter((t) => { re.lastIndex = 0; return re.test(t.kontext) })
    .sort((a, b) => buchRang.get(a.buch) - buchRang.get(b.buch) || a.kapitel - b.kapitel || a.vers - b.vers)
})
const buecher = computed(() => {
  const m = new Map()
  for (const t of treffer.value) m.set(t.buch, (m.get(t.buch) || 0) + 1)
  return [...m.entries()]
})
const gefiltert = computed(() => treffer.value.filter((t) => !buchFilter.value || t.buch === buchFilter.value))
const gezeigt = computed(() => gefiltert.value.slice(0, sichtbar.value))

// Eine Zeile: Ausschnitt ab kurz vor dem ersten Treffer, als Teile mit Markierung (kein v-html).
function zeile(kontext) {
  const re = muster.value
  re.lastIndex = 0
  const erster = re.exec(kontext)
  let start = erster ? Math.max(0, erster.index - (window.innerWidth < 640 ? 12 : 30)) : 0
  if (start > 0) { const leer = kontext.indexOf(' ', start); start = leer > 0 && leer < erster.index ? leer + 1 : start }
  const text = kontext.slice(start)
  const stuecke = []
  let pos = 0
  re.lastIndex = 0
  for (const m of text.matchAll(re)) {
    if (m.index > pos) stuecke.push({ t: text.slice(pos, m.index) })
    stuecke.push({ t: m[0], mark: true })
    pos = m.index + m[0].length
  }
  if (pos < text.length) stuecke.push({ t: text.slice(pos) })
  return { vorne: start > 0, stuecke }
}

const anzeige = (t) => `${t.buch} ${t.kapitel},${t.vers}`
const vorhanden = computed(() => new Set(props.eintrag.stellen || []))
function oeffnen(t) { oeffneBibelstelle(anzeige(t)) }
function uebernehmen(liste) {
  const neu = liste.filter((t) => !vorhanden.value.has(t.stelle)).map(anzeige)
  if (neu.length) emit('uebernehmen', neu)
}
const neueGezeigt = computed(() => gezeigt.value.filter((t) => !vorhanden.value.has(t.stelle)))
</script>

<template>
  <section class="mt-3 grid min-w-0 grid-cols-1 gap-2 rounded-lg bg-backdrop p-2 sm:p-3" :aria-label="`Stellen zu ${hauptwort}`">
    <div class="flex items-start justify-between gap-2">
      <p class="min-w-0 text-sm">
        <span class="font-semibold">„{{ woerter.join('“, „') }}“ in der ganzen Bibel</span>
        <span v-if="!laedt && !fehler" class="block text-xs text-slate-500 dark:text-slate-400">
          {{ treffer.length }} {{ treffer.length === 1 ? 'Stelle' : 'Stellen' }} in {{ buecher.length }} {{ buecher.length === 1 ? 'Buch' : 'Büchern' }}
        </span>
      </p>
      <button type="button" class="btn btn-ghost !p-1.5 shrink-0" aria-label="Stellensuche schließen" @click="emit('schliessen')">✕</button>
    </div>

    <div class="flex flex-wrap gap-x-4 gap-y-1 text-xs">
      <label class="inline-flex items-center gap-1.5">
        <input v-model="auchLaengere" type="checkbox" /> auch Wörter, die so anfangen
      </label>
      <label v-if="varianten.length" class="inline-flex items-center gap-1.5">
        <input v-model="mitVarianten" type="checkbox" /> mit {{ varianten.join(', ') }}
      </label>
    </div>

    <p v-if="laedt" class="text-sm text-slate-500 dark:text-slate-400">Sucht in allen Büchern …</p>
    <p v-else-if="fehler" class="text-sm text-rose-600 dark:text-rose-400">{{ fehler }}</p>
    <template v-else-if="treffer.length">
      <div v-if="buecher.length > 1" class="flex flex-wrap gap-1">
        <button v-for="[b, n] in buecher" :key="b" type="button"
          class="rounded-full px-2 py-0.5 text-xs" :class="buchFilter === b ? 'bg-primary text-white' : 'bg-theme'"
          @click="buchFilter = buchFilter === b ? '' : b; sichtbar = SCHRITT">{{ b }} {{ n }}</button>
      </div>
      <ul class="divide-y divide-highlight rounded-md bg-theme text-[13px] sm:text-sm">
        <li v-for="t in gezeigt" :key="t.stelle" class="flex items-center gap-1">
          <button type="button" class="flex min-w-0 flex-1 items-baseline gap-1.5 px-2 py-1.5 text-left hover:bg-highlight"
            :title="`${anzeige(t)} im Bibel-Leser öffnen`" @click="oeffnen(t)">
            <span class="w-[4.2rem] shrink-0 font-medium text-primary sm:w-[4.5rem]">{{ anzeige(t) }}</span>
            <span class="min-w-0 flex-1 truncate">
              <template v-if="zeile(t.kontext).vorne">…</template><template v-for="(s, i) in zeile(t.kontext).stuecke" :key="i"><mark v-if="s.mark" class="rounded bg-amber-200 px-0.5 text-inherit dark:bg-amber-500/40">{{ s.t }}</mark><template v-else>{{ s.t }}</template></template>
            </span>
          </button>
          <span v-if="vorhanden.has(t.stelle)" class="w-8 shrink-0 text-center text-xs text-emerald-600" title="Schon im Eintrag">✓</span>
          <button v-else type="button" class="btn btn-ghost w-8 shrink-0 !p-1 text-base" :disabled="speichert"
            :aria-label="`${anzeige(t)} als Bibelstelle übernehmen`" @click="uebernehmen([t])">+</button>
        </li>
      </ul>
      <div class="flex flex-wrap items-center gap-2">
        <button v-if="gefiltert.length > sichtbar" type="button" class="btn btn-outline !py-1 !text-sm" @click="sichtbar += SCHRITT">
          Weitere {{ Math.min(SCHRITT, gefiltert.length - sichtbar) }} zeigen
        </button>
        <button v-if="neueGezeigt.length > 1" type="button" class="btn btn-ghost !py-1 !text-sm" :disabled="speichert"
          @click="uebernehmen(neueGezeigt)">Alle {{ neueGezeigt.length }} angezeigten übernehmen</button>
      </div>
    </template>
    <p v-else class="text-sm text-slate-500 dark:text-slate-400">Keine Stelle gefunden.</p>
  </section>
</template>
