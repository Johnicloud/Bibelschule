<script setup>
import { computed, inject, onBeforeUnmount, onMounted, ref } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import { lexikonStelle } from '../../application/registerService'
import { kategorieAusRegisterArt } from '../../application/lexikonKategorien'
const auth = inject('auth')

// Personen und Orte aus dem Register ins allgemeine Lexikon übernehmen. Gibt es den Begriff dort schon
// (gleicher oder sehr ähnlicher Name), stehen beide Einträge nebeneinander und man entscheidet je Begriff:
// zusammenführen (Feld für Feld), als neuen Eintrag anlegen oder überspringen. Ohne Entscheidung passiert nichts.
const props = defineProps({
  eintraege: { type: Array, required: true }, // Register-Einträge [{ id, name }]
  subjectId: { type: String, required: true },
})
const emit = defineEmits(['close', 'done'])
const register = inject('register')
const glossar = inject('glossar')

const laedt = ref(true)
const fehler = ref('')
const posten = ref([])   // je Register-Eintrag: { v (Vorschlag), treffer, wahl, zielId, felder, ergebnis }
const laeuft = ref(false)
const fertig = ref(false)

const GRUND = { verknuepft: 'schon verknüpft', gleich: 'gleicher Name', aehnlich: 'ähnlicher Name' }

async function laden() {
  laedt.value = true
  fehler.value = ''
  try {
    const vorschlaege = await register.lexikonVorschlaege(props.eintraege.map((e) => e.id))
    const treffer = await glossar.aehnlich(vorschlaege.map((v) => ({ name: v.wort, subject_id: v.subject_id, register_id: v.register_id, eintrag_id: v.entry_id })))
    posten.value = vorschlaege.map((v, i) => ({
      v, treffer: treffer[i], wahl: treffer[i].length ? '' : 'neu', zielId: treffer[i][0]?.eintrag.id || '',
      felder: { wort: 'lexikon', erklaerung: 'beide', stellen: 'beide' }, ergebnis: '',
    }))
  } catch (e) { fehler.value = e.message }
  laedt.value = false
}

const ziel = (p) => p.treffer.find((t) => t.eintrag.id === p.zielId)?.eintrag
const offen = computed(() => posten.value.filter((p) => !p.wahl).length)
const anzahl = computed(() => posten.value.filter((p) => p.wahl && p.wahl !== 'skip').length)
const registerStellen = (p) => p.v.stellen
const lexikonStellen = (e) => (e?.stellen || []).map(lexikonStelle)

function verbinden(a, b) {
  a = (a || '').trim(); b = (b || '').trim()
  if (!a) return b
  if (!b || a.includes(b)) return a
  return `${a}\n\n${b}`
}
function zusammengefuehrt(p) {
  const e = ziel(p)
  const f = p.felder
  return {
    wort: f.wort === 'register' ? p.v.wort : e.wort,
    transliteration: e.transliteration,
    erklaerung: f.erklaerung === 'lexikon' ? e.erklaerung : f.erklaerung === 'register' ? p.v.erklaerung : verbinden(e.erklaerung, p.v.erklaerung),
    stellen: f.stellen === 'lexikon' ? lexikonStellen(e) : f.stellen === 'register' ? registerStellen(p) : [...lexikonStellen(e), ...registerStellen(p)],
  }
}

async function ausfuehren() {
  fehler.value = ''
  // Zusammenführen gilt als heikel: erst frisch bestätigen (Authentik), sonst holt http.js die Bestätigung.
  if (posten.value.some((p) => p.wahl === 'merge')) {
    try { await auth.frisch() } catch { return }
  }
  laeuft.value = true
  for (const p of posten.value) {
    if (p.wahl === 'skip') { p.ergebnis = 'übersprungen'; continue }
    if (p.ergebnis.startsWith('✓')) continue
    try {
      let id
      if (p.wahl === 'merge') {
        const e = ziel(p)
        id = e.id
        await glossar.update(id, zusammengefuehrt(p))
      } else {
        id = (await glossar.add({ wort: p.v.wort, transliteration: '', erklaerung: p.v.erklaerung, stellen: p.v.stellen,
          kategorie: kategorieAusRegisterArt(p.v.art) || undefined })).id
      }
      // Schon verknüpft ist kein Fehler (der Dienst legt keinen zweiten Verweis an). Die Herkunft setzt die
      // Kategorie (Person/Ort), auch beim Zusammenführen in einen „Begriff“.
      await glossar.registerVerweisHinzufuegen(id, p.v.subject_id, p.v.register_id, p.v.entry_id, p.v.art)
      p.ergebnis = p.wahl === 'merge' ? '✓ zusammengeführt' : '✓ neu angelegt'
    } catch (e) { p.ergebnis = `Fehler: ${e.message}` }
  }
  laeuft.value = false
  fertig.value = true
  emit('done')
}

function schliessen() {
  // Nachfrage nur, wenn schon über ein Duplikat entschieden wurde (sonst geht nichts verloren)
  if (!fertig.value && !laeuft.value && posten.value.some((p) => p.treffer.length && p.wahl) && !confirm('Übernahme abbrechen? Es wurde noch nichts übernommen.')) return
  emit('close')
}
function taste(ev) { if (ev.key === 'Escape' && !laeuft.value) schliessen() }
onMounted(() => { laden(); window.addEventListener('keydown', taste); document.body.style.overflow = 'hidden' })
onBeforeUnmount(() => { window.removeEventListener('keydown', taste); document.body.style.overflow = '' })

const wahlKlasse = (aktiv) => (aktiv ? 'border-primary ring-2 ring-primary bg-teal-50 dark:bg-teal-500/10' : 'border-highlight')
</script>

<template>
  <Teleport to="body">
    <div class="fixed inset-0 z-50 bg-black/40 sm:grid sm:place-items-center sm:p-4" @click.self="schliessen">
      <div role="dialog" aria-modal="true" aria-label="Ins Lexikon übernehmen"
        class="flex h-full w-full flex-col bg-theme text-theme-inv shadow-xl sm:h-auto sm:max-h-[90vh] sm:max-w-3xl sm:rounded-2xl sm:border sm:border-highlight">
        <header class="flex items-center gap-2 border-b border-highlight px-4 pb-2 pt-[max(0.5rem,env(safe-area-inset-top))]">
          <div class="min-w-0 flex-1">
            <p class="text-xs uppercase tracking-wide opacity-60">Ins Lexikon übernehmen</p>
            <h2 class="text-lg font-semibold leading-tight">{{ eintraege.length }} {{ eintraege.length === 1 ? 'Eintrag' : 'Einträge' }}</h2>
          </div>
          <button type="button" class="grid h-10 w-10 place-items-center rounded-lg opacity-70 hover:bg-backdrop hover:opacity-100"
            aria-label="Schließen" title="Schließen" :disabled="laeuft" @click="schliessen">
            <AppIcon name="x" class="h-5 w-5" />
          </button>
        </header>

        <div class="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-4 py-3">
          <p v-if="laedt" class="leer">Suche im Lexikon nach gleichen Begriffen …</p>
          <ol v-else class="grid gap-3">
            <li v-for="p in posten" :key="p.v.entry_id" class="rounded-xl border border-highlight p-3">
              <div class="flex flex-wrap items-baseline gap-x-2">
                <h3 class="font-semibold">{{ p.v.wort }}</h3>
                <span class="text-xs opacity-60">{{ p.v.register_name }}</span>
                <span v-if="p.ergebnis" class="ml-auto text-sm" :class="p.ergebnis.startsWith('Fehler') ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-700 dark:text-emerald-400'">{{ p.ergebnis }}</span>
                <span v-else-if="!p.treffer.length" class="ml-auto text-xs opacity-70">nicht im Lexikon</span>
                <span v-else class="ml-auto text-xs font-medium text-amber-700 dark:text-amber-300">Im Lexikon gefunden</span>
              </div>

              <template v-if="!p.ergebnis">
                <!-- ohne Treffer: neu anlegen oder überspringen -->
                <div v-if="!p.treffer.length" class="mt-2 flex flex-wrap gap-2">
                  <button type="button" class="btn !px-3 !py-1.5" :class="p.wahl === 'neu' ? 'btn-primary' : 'btn-outline'" @click="p.wahl = 'neu'">Neu anlegen</button>
                  <button type="button" class="btn !px-3 !py-1.5" :class="p.wahl === 'skip' ? 'btn-primary' : 'btn-outline'" @click="p.wahl = 'skip'">Überspringen</button>
                </div>

                <template v-else>
                  <fieldset v-if="p.treffer.length > 1" class="mt-2 grid gap-1 text-sm">
                    <legend class="mb-1 text-xs opacity-70">Mehrere ähnliche Lexikon-Einträge, welcher ist gemeint?</legend>
                    <label v-for="t in p.treffer" :key="t.eintrag.id" class="flex items-center gap-2">
                      <input v-model="p.zielId" type="radio" :value="t.eintrag.id" class="h-4 w-4" />
                      {{ t.eintrag.wort }} <span class="text-xs opacity-60">({{ GRUND[t.grund] }})</span>
                    </label>
                  </fieldset>
                  <p v-else class="mt-1 text-xs opacity-70">„{{ ziel(p).wort }}“ im Lexikon: {{ GRUND[p.treffer[0].grund] }}</p>

                  <div class="mt-2 grid grid-cols-3 gap-1.5" role="group" aria-label="Was tun?">
                    <button type="button" class="btn !px-2 !py-1.5 text-xs sm:text-sm" :class="p.wahl === 'merge' ? 'btn-primary' : 'btn-outline'" @click="p.wahl = 'merge'">Zusammen­führen</button>
                    <button type="button" class="btn !px-2 !py-1.5 text-xs sm:text-sm" :class="p.wahl === 'neu' ? 'btn-primary' : 'btn-outline'" @click="p.wahl = 'neu'">Neuer Eintrag</button>
                    <button type="button" class="btn !px-2 !py-1.5 text-xs sm:text-sm" :class="p.wahl === 'skip' ? 'btn-primary' : 'btn-outline'" @click="p.wahl = 'skip'">Über­springen</button>
                  </div>

                  <!-- beide Einträge nebeneinander, beim Zusammenführen je Feld wählbar -->
                  <div class="mt-3 grid grid-cols-2 gap-x-2 gap-y-1 text-sm">
                    <p class="text-xs font-semibold opacity-70">Lexikon</p>
                    <p class="text-xs font-semibold opacity-70">Register</p>
                    <template v-for="feld in [['wort', 'Begriff'], ['erklaerung', 'Erklärung'], ['stellen', 'Bibelstellen']]" :key="feld[0]">
                      <p class="col-span-2 mt-2 text-xs opacity-60">{{ feld[1] }}</p>
                      <button type="button" class="min-w-0 rounded-lg border p-2 text-left" :disabled="p.wahl !== 'merge'"
                        :class="p.wahl === 'merge' ? wahlKlasse(p.felder[feld[0]] === 'lexikon' || p.felder[feld[0]] === 'beide') : 'border-highlight'"
                        :aria-pressed="p.wahl === 'merge' && p.felder[feld[0]] !== 'register'" @click="p.felder[feld[0]] = 'lexikon'">
                        <span v-if="feld[0] === 'wort'" class="break-words font-medium">{{ ziel(p).wort }}</span>
                        <span v-else-if="feld[0] === 'erklaerung'" class="line-clamp-6 whitespace-pre-line break-words">{{ ziel(p).erklaerung || '–' }}</span>
                        <span v-else class="break-words">{{ lexikonStellen(ziel(p)).join('; ') || '–' }}</span>
                      </button>
                      <button type="button" class="min-w-0 rounded-lg border p-2 text-left" :disabled="p.wahl !== 'merge'"
                        :class="p.wahl === 'merge' ? wahlKlasse(p.felder[feld[0]] === 'register' || p.felder[feld[0]] === 'beide') : 'border-highlight'"
                        :aria-pressed="p.wahl === 'merge' && p.felder[feld[0]] !== 'lexikon'" @click="p.felder[feld[0]] = 'register'">
                        <span v-if="feld[0] === 'wort'" class="break-words font-medium">{{ p.v.wort }}</span>
                        <span v-else-if="feld[0] === 'erklaerung'" class="line-clamp-6 whitespace-pre-line break-words">{{ p.v.erklaerung || '–' }}</span>
                        <span v-else class="break-words">{{ p.v.stellen.join('; ') || '–' }}</span>
                      </button>
                      <button v-if="p.wahl === 'merge' && feld[0] !== 'wort'" type="button"
                        class="col-span-2 justify-self-center rounded-full px-3 py-1 text-xs"
                        :class="p.felder[feld[0]] === 'beide' ? 'bg-primary text-white' : 'border border-highlight'"
                        :aria-pressed="p.felder[feld[0]] === 'beide'" @click="p.felder[feld[0]] = 'beide'">beides behalten</button>
                    </template>
                  </div>
                </template>
                <p v-if="p.v.weitere_stellen.length" class="mt-2 text-xs opacity-60">
                  Stellen ohne Vers ({{ p.v.weitere_stellen.join('; ') }}) kann das Lexikon nicht verknüpfen, sie stehen in der Erklärung.
                </p>
              </template>
            </li>
          </ol>
        </div>

        <footer class="border-t border-highlight px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-2">
          <p v-if="fehler" class="mb-2 text-sm text-rose-600 dark:text-rose-400" role="alert">{{ fehler }}</p>
          <p v-else-if="offen && !fertig" class="mb-2 text-sm text-amber-700 dark:text-amber-300">
            Bei {{ offen }} {{ offen === 1 ? 'Begriff' : 'Begriffen' }} bitte wählen: zusammenführen, neu oder überspringen.
          </p>
          <div class="flex flex-wrap justify-end gap-2">
            <button v-if="!fertig" type="button" class="btn btn-outline" :disabled="laeuft" @click="schliessen">Abbrechen</button>
            <button v-if="!fertig" type="button" class="btn btn-primary" :disabled="laedt || laeuft || offen > 0 || !anzahl" @click="ausfuehren">
              {{ laeuft ? 'Übernimmt …' : `Übernehmen (${anzahl})` }}
            </button>
            <button v-else type="button" class="btn btn-primary" @click="emit('close')">Fertig</button>
          </div>
        </footer>
      </div>
    </div>
  </Teleport>
</template>
