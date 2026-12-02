<script setup>
// Knopf „Exportieren“ mit Menü: Drucken, PDF, CSV, Text, Kopieren. Vorher lassen sich die optionalen Felder
// an- und abwählen (z. B. „Bibelstellen“). Exportiert wird genau, was die App als `zeilen` übergibt –
// also das, was gerade gefiltert/sichtbar ist. Am Handy erscheint das Menü als Blatt von unten.
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { useMerker } from '../composables/useAnsicht'
import { aktiveSpalten, alsCsv, alsText, dateiname, deDatum, druckHtml, standardAuswahl } from './exportFormate'
import { drucken, herunterladen, kopieren } from './browserExport'
import ListenSymbol from './ListenSymbol.vue'

const props = defineProps({
  app: { type: String, required: true },            // für den Dateinamen, z. B. 'Bibelschule'
  liste: { type: [String, Array], required: true }, // z. B. ['Register', 'Namen'] -> bibelschule-register-namen-…
  titel: { type: String, default: '' },             // Überschrift im Druck und in der Textdatei
  untertitel: { type: String, default: '' },        // z. B. „Fach Altes Testament · alphabetisch“
  spalten: { type: Array, required: true },
  zeilen: { type: Array, required: true },
  merkSchluessel: { type: String, default: '' },    // Auswahl der Felder je Liste und Gerät merken
  formate: { type: Array, default: () => ['drucken', 'pdf', 'csv', 'txt', 'kopieren'] },
  // Optional: CSV vom Server holen (große Listen), bekommt die Keys der aktiven Spalten, liefert einen Blob.
  serverCsv: { type: Function, default: null },
  einheit: { type: Array, default: () => ['Eintrag', 'Einträge'] },
  nurSymbol: { type: Boolean, default: false },      // Knopf ohne Text (enge Leisten, z. B. ListenKopf kompakt)
  // Optional: im Menü „gruppieren“ an-/abwählbar, gilt für Drucken, PDF, Text und Kopieren (CSV bleibt flach,
  // dort gehört die Gruppe als eigene Spalte hinein). { option: 'Nach Kategorie gruppieren', titel: (zeile) => 'Orte',
  // rang: (zeile) => 1 (optional, Reihenfolge der Gruppen; ohne rang bleibt die Reihenfolge der Zeilen), standard: true }
  gruppen: { type: Object, default: null },
})

const offen = ref(false)
const meldung = ref('')
const fehler = ref('')
const knopf = ref(null)
const menue = ref(null)
const lage = ref({})
const handy = ref(false)

const optionale = computed(() => props.spalten.filter((s) => s.optional))
const auswahl = props.merkSchluessel
  ? useMerker(`${props.merkSchluessel}.felder`, {}, (w) => typeof w === 'object' && !Array.isArray(w))
  : ref({})
const gewaehlt = (s) => auswahl.value[s.key] ?? standardAuswahl([s])[s.key]
function umschalten(s) { auswahl.value = { ...auswahl.value, [s.key]: !gewaehlt(s) } }
const aktive = computed(() => aktiveSpalten(props.spalten, Object.fromEntries(optionale.value.map((s) => [s.key, gewaehlt(s)]))))

const gruppiertGemerkt = props.merkSchluessel
  ? useMerker(`${props.merkSchluessel}.gruppiert`, null, (w) => typeof w === 'boolean')
  : ref(null)
const gruppiert = computed({
  get: () => !!props.gruppen && (gruppiertGemerkt.value ?? props.gruppen.standard !== false),
  set: (w) => { gruppiertGemerkt.value = w },
})
// Beim Gruppieren stabil nach `rang` sortieren, damit jede Gruppe nur einmal vorkommt.
const exportZeilen = computed(() => {
  if (!gruppiert.value || !props.gruppen.rang) return props.zeilen
  return props.zeilen.map((z, i) => [z, i]).sort((a, b) => props.gruppen.rang(a[0]) - props.gruppen.rang(b[0]) || a[1] - b[1]).map(([z]) => z)
})

const anzahlText = computed(() => `${props.zeilen.length} ${props.zeilen.length === 1 ? props.einheit[0] : props.einheit[1]}`)
// „mit Bibelstellen“ / „ohne Bibelstellen“ – steht im Druck unter dem Titel
// Felder, die von sich aus aus sind (standard: false), werden nur genannt, wenn man sie dazunimmt.
const felderText = computed(() => optionale.value
  .filter((s) => gewaehlt(s) || s.standard !== false)
  .map((s) => `${gewaehlt(s) ? 'mit' : 'ohne'} ${s.option || s.titel}`).join(', '))
const unterzeile = computed(() => [props.untertitel, `Stand ${deDatum()}`, anzahlText.value, felderText.value].filter(Boolean).join(' · '))
const name = (endung) => dateiname({ app: props.app, liste: props.liste, endung })
const kopf = computed(() => ({ titel: props.titel, untertitel: unterzeile.value, gruppe: gruppiert.value ? props.gruppen.titel : null }))

const EINTRAEGE = [
  { id: 'drucken', text: 'Drucken', hinweis: 'A4, nur die Liste', symbol: 'drucker' },
  { id: 'pdf', text: 'Als PDF sichern', hinweis: 'Über den Druckdialog', symbol: 'pdf' },
  { id: 'csv', text: 'CSV-Datei', hinweis: 'Für Excel und Numbers', symbol: 'tabelle' },
  { id: 'txt', text: 'Textdatei', hinweis: '.txt', symbol: 'text' },
  { id: 'kopieren', text: 'Kopieren', hinweis: 'In die Zwischenablage', symbol: 'kopieren' },
]
const eintraege = computed(() => EINTRAEGE.filter((e) => props.formate.includes(e.id)))
const PDF_HINWEIS = 'Im Druckdialog „Als PDF sichern“ wählen. iPhone: oben auf Teilen tippen, dann „In Dateien sichern“.'

async function ausfuehren(id) {
  fehler.value = ''
  meldung.value = ''
  try {
    if (id === 'drucken' || id === 'pdf') {
      schliessen()
      drucken(druckHtml(aktive.value, exportZeilen.value, kopf.value), { titel: name('pdf').replace(/\.pdf$/, '') })
    } else if (id === 'csv') {
      const inhalt = props.serverCsv ? await props.serverCsv(aktive.value.map((s) => s.key)) : alsCsv(aktive.value, exportZeilen.value)
      herunterladen(inhalt, name('csv'), 'text/csv;charset=utf-8')
      schliessen()
    } else if (id === 'txt') {
      herunterladen(alsText(aktive.value, exportZeilen.value, kopf.value), name('txt'), 'text/plain;charset=utf-8')
      schliessen()
    } else if (id === 'kopieren') {
      await kopieren(alsText(aktive.value, exportZeilen.value, kopf.value))
      meldung.value = `${anzahlText.value} kopiert.`
    }
  } catch (e) { fehler.value = e?.message || 'Export fehlgeschlagen.' }
}

function platzieren() {
  handy.value = window.innerWidth < 640
  if (handy.value || !knopf.value) { lage.value = {}; return }
  const r = knopf.value.getBoundingClientRect()
  lage.value = { top: `${Math.round(r.bottom + 6)}px`, right: `${Math.max(8, Math.round(window.innerWidth - r.right))}px` }
}
function oeffnen() {
  platzieren()
  offen.value = true
  meldung.value = ''
  fehler.value = ''
  window.addEventListener('resize', schliessen)
  if (!handy.value) window.addEventListener('scroll', schliessen, { passive: true })
  window.addEventListener('keydown', taste)
  nextTick(() => menue.value?.querySelector('button, input')?.focus())
}
function schliessen() {
  if (!offen.value) return
  offen.value = false
  window.removeEventListener('resize', schliessen)
  window.removeEventListener('scroll', schliessen)
  window.removeEventListener('keydown', taste)
  knopf.value?.focus({ preventScroll: true })
}
function taste(ev) { if (ev.key === 'Escape') schliessen() }
onBeforeUnmount(schliessen)
</script>

<template>
  <button ref="knopf" type="button" class="btn btn-outline !py-2" :class="nurSymbol ? '!px-3' : ''" :aria-expanded="offen"
    aria-haspopup="dialog" :title="nurSymbol ? 'Exportieren' : undefined" :disabled="!zeilen.length" @click="offen ? schliessen() : oeffnen()">
    <ListenSymbol name="export" />
    <span :class="nurSymbol ? 'sr-only' : ''">Exportieren</span>
  </button>

  <Teleport to="body">
    <div v-if="offen" class="fixed inset-0 z-50" :class="handy ? 'bg-black/40' : ''" @click.self="schliessen">
      <div ref="menue" role="dialog" aria-label="Exportieren" :style="lage"
        class="fixed max-h-[85vh] overflow-y-auto border border-highlight bg-theme text-theme-inv shadow-xl"
        :class="handy ? 'inset-x-0 bottom-0 rounded-t-2xl px-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-3'
          : 'w-80 rounded-2xl p-3'">
        <div v-if="handy" class="mx-auto mb-2 h-1 w-10 rounded-full bg-highlight" aria-hidden="true" />
        <div class="mb-2 flex items-baseline justify-between gap-2 px-1">
          <h2 class="text-base font-semibold">Exportieren</h2>
          <span class="text-xs opacity-70">{{ anzahlText }}</span>
        </div>

        <fieldset v-if="optionale.length || gruppen" class="mb-2 rounded-xl bg-backdrop px-3 py-2">
          <legend class="sr-only">Felder im Export</legend>
          <p class="mb-1 text-xs opacity-70">Mit im Export:</p>
          <label v-for="s in optionale" :key="s.key" class="flex min-h-[40px] cursor-pointer items-center gap-3 text-sm">
            <input type="checkbox" class="h-5 w-5 shrink-0 accent-[var(--color-primary)]" :checked="gewaehlt(s)" @change="umschalten(s)" />
            <span>{{ s.option || s.titel }}</span>
          </label>
          <label v-if="gruppen" class="flex min-h-[40px] cursor-pointer items-center gap-3 text-sm">
            <input v-model="gruppiert" type="checkbox" class="h-5 w-5 shrink-0 accent-[var(--color-primary)]" />
            <span>{{ gruppen.option || 'Gruppieren' }}</span>
          </label>
        </fieldset>

        <ul class="grid gap-0.5">
          <li v-for="e in eintraege" :key="e.id">
            <button type="button" class="flex min-h-[48px] w-full items-center gap-3 rounded-xl px-2 text-left transition hover:bg-backdrop"
              @click="ausfuehren(e.id)">
              <ListenSymbol :name="e.symbol" class="shrink-0 text-primary" />
              <span class="min-w-0">
                <span class="block text-sm font-medium">{{ e.text }}</span>
                <span class="block text-xs opacity-60">{{ e.hinweis }}</span>
              </span>
            </button>
          </li>
        </ul>
        <p v-if="formate.includes('pdf')" class="mt-1 px-2 text-xs opacity-60">{{ PDF_HINWEIS }}</p>
        <p v-if="meldung" class="mt-2 px-2 text-sm text-success" role="status">{{ meldung }}</p>
        <p v-if="fehler" class="mt-2 px-2 text-sm text-error" role="alert">{{ fehler }}</p>
        <button v-if="handy" type="button" class="btn btn-ghost mt-2 w-full" @click="schliessen">Schließen</button>
      </div>
    </div>
  </Teleport>
</template>
