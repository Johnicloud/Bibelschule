<script setup>
import { computed, inject, onBeforeUnmount, onMounted, ref } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import SteckbriefFeld from './SteckbriefFeld.vue'
import BeziehungenAbschnitt from './BeziehungenAbschnitt.vue'
import { FELDTYPEN } from '../../application/registerService'

// Steckbrief einer Person bzw. Ortsbeschreibung eines Orts: Felder ausfüllen, Gruppen zuordnen, Felder verwalten.
// Modell und Regeln (es geht nichts ohne Rückfrage verloren): register/STECKBRIEF.md
const props = defineProps({
  entry: { type: Object, required: true }, // { id, name, lat, lon }
  subjectId: { type: String, required: true },
  bereich: { type: String, default: 'personen' }, // 'personen' (Steckbrief) | 'orte' (Ortsbeschreibung)
})
const T = computed(() => (props.bereich === 'orte'
  ? { titel: 'Ortsbeschreibung', alle: 'alle Orte', fuerAlle: 'Für alle Orte', giltAlle: 'Gilt für alle Orte', einer: 'Ort', mehrere: 'Orte',
      beispiel: 'z. B. Städte, Berge, Gewässer', leer: 'Noch keine Gruppen, z. B. Städte, Berge, Gewässer.', feldBsp: 'Name, z. B. Einwohner' }
  : { titel: 'Steckbrief', alle: 'alle Personen', fuerAlle: 'Für alle Personen', giltAlle: 'Gilt für alle Personen', einer: 'Person', mehrere: 'Personen',
      beispiel: 'z. B. Könige', leer: 'Noch keine Gruppen, z. B. Könige, Propheten, Apostel.', feldBsp: 'Name, z. B. Stamm' }))
const emit = defineEmits(['close', 'changed'])
const register = inject('register')
// Die Namen bei Beziehungen springen zur anderen Person: der Dialog zeigt dann deren Steckbrief, „Zurück“ führt zurück.
const aktuell = ref({ ...props.entry })
const verlauf = ref([])

const laedt = ref(true)
const fehler = ref('')
const hinweis = ref('')
const modus = ref('ausfuellen') // 'ausfuellen' | 'verwalten'
const steckbrief = ref(null)     // Antwort GET /entries/{id}/steckbrief
const alleFelder = ref([])       // alle Felder des Fachs mit werte_anzahl
const gruppen = ref([])
const personen = ref([])
const orte = ref([])
const werte = ref({})            // feld_id -> Wert (lokal bearbeitet)
const geaendert = ref(false)
const speichert = ref(false)
const zeigeAusgeblendete = ref(false)

const sichtbareFelder = computed(() => (steckbrief.value?.felder || []).filter((f) => zeigeAusgeblendete.value || !f.ausgeblendet))
const ausgeblendetAnzahl = computed(() => (steckbrief.value?.felder || []).filter((f) => f.ausgeblendet).length)
const meineGruppen = computed(() => new Set(steckbrief.value?.gruppen || []))

function wertAusServer(f) {
  return f.typ === 'bibelstelle' && Array.isArray(f.wert) ? f.wert.join('; ') : f.wert
}
function uebernehmen(sb, alles = true) {
  steckbrief.value = sb
  const neu = {}
  for (const f of sb.felder) neu[f.id] = alles || !(f.id in werte.value) ? wertAusServer(f) : werte.value[f.id]
  werte.value = neu
}

async function laden() {
  laedt.value = true
  fehler.value = ''
  try {
    const [sb, felder, gr] = await Promise.all([
      register.steckbrief(aktuell.value.id), register.felder(props.subjectId, props.bereich), register.gruppen(props.subjectId, props.bereich),
      personenLaden()])
    alleFelder.value = felder
    gruppen.value = gr
    uebernehmen(sb)
    geaendert.value = false
  } catch (e) { fehler.value = e.message }
  laedt.value = false
}

async function personenLaden() {
  const l = await register.personenUndOrte(props.subjectId)
  personen.value = l.personen
  orte.value = l.orte
}

// Zur anderen Person springen (Name bei einer Beziehung antippen) und zurück
function wechseln(ziel, zurueck = false) {
  if (geaendert.value && !confirm(`Änderungen ${bereichText()} verwerfen?`)) return
  if (!zurueck) verlauf.value = [...verlauf.value, aktuell.value]
  aktuell.value = { ...ziel }
  modus.value = 'ausfuellen'
  hinweis.value = ''
  laden()
}
function zurueck() {
  const ziel = verlauf.value[verlauf.value.length - 1]
  verlauf.value = verlauf.value.slice(0, -1)
  wechseln(ziel, true)
}

function setzeWert(id, v) { werte.value = { ...werte.value, [id]: v }; geaendert.value = true }

function zumSenden() {
  const out = {}
  for (const f of steckbrief.value.felder) {
    let v = werte.value[f.id]
    if (f.typ === 'bibelstelle' && typeof v === 'string') v = v.trim() ? [v] : null
    if (f.typ === 'ereignisse' && Array.isArray(v)) v = v.filter((z) => (z.text || '').trim() || (z.stellen || '').trim())
    out[f.id] = v === '' ? null : v
  }
  return out
}

async function speichern(schliessen = true) {
  fehler.value = ''
  speichert.value = true
  try {
    uebernehmen(await register.setWerte(aktuell.value.id, zumSenden()))
    geaendert.value = false
    emit('changed')
    if (schliessen) emit('close')
    return true
  } catch (e) { fehler.value = e.message; return false } finally { speichert.value = false }
}

const bereichText = () => (props.bereich === 'orte' ? 'an der Ortsbeschreibung' : 'am Steckbrief')
function schliessen() {
  if (geaendert.value && !confirm(`Änderungen ${bereichText()} verwerfen?`)) return
  emit('close')
}
function taste(ev) { if (ev.key === 'Escape') schliessen() }
onMounted(() => { laden(); window.addEventListener('keydown', taste); document.body.style.overflow = 'hidden' })
onBeforeUnmount(() => { window.removeEventListener('keydown', taste); document.body.style.overflow = '' })

// Gruppen der Person
async function gruppeUmschalten(g) {
  fehler.value = ''
  const neu = meineGruppen.value.has(g.id) ? [...meineGruppen.value].filter((x) => x !== g.id) : [...meineGruppen.value, g.id]
  try {
    uebernehmen(await register.setGruppen(aktuell.value.id, neu), false) // ungespeicherte Eingaben bleiben
    gruppen.value = await register.gruppen(props.subjectId, props.bereich)
    emit('changed')
  } catch (e) { fehler.value = e.message }
}
const neueGruppe = ref('')
async function gruppeAnlegen() {
  if (!neueGruppe.value.trim()) return
  fehler.value = ''
  try {
    const g = await register.createGruppe(props.subjectId, neueGruppe.value, props.bereich)
    neueGruppe.value = ''
    gruppen.value = await register.gruppen(props.subjectId, props.bereich)
    if (modus.value === 'ausfuellen') await gruppeUmschalten(g)
  } catch (e) { fehler.value = e.message }
}
async function gruppeUmbenennen(g, name) {
  if (!name.trim() || name.trim() === g.name) return
  fehler.value = ''
  try { await register.renameGruppe(g.id, name); gruppen.value = await register.gruppen(props.subjectId, props.bereich) } catch (e) { fehler.value = e.message }
}
async function gruppeLoeschen(g) {
  const wer = g.anzahl ? ` Sie ist ${g.anzahl} ${g.anzahl === 1 ? T.value.einer : T.value.mehrere} zugeordnet, die Einträge selbst bleiben.` : ''
  if (!confirm(`Gruppe „${g.name}“ löschen?${wer}`)) return
  fehler.value = ''
  try {
    await register.deleteGruppe(g.id)
    await nachVerwalten()
  } catch (e) { fehler.value = e.message }
}

// Felder verwalten
async function nachVerwalten() {
  const [sb, felder, gr] = await Promise.all([register.steckbrief(aktuell.value.id), register.felder(props.subjectId, props.bereich), register.gruppen(props.subjectId, props.bereich)])
  alleFelder.value = felder
  gruppen.value = gr
  uebernehmen(sb, false)
  emit('changed')
}
async function zuVerwalten() {
  if (geaendert.value && !(await speichern(false))) return
  hinweis.value = ''
  modus.value = 'verwalten'
}

function geltungText(f) {
  if (f.geltung === 'alle') return T.value.alle
  if (f.geltung === 'gruppe') return `Gruppe ${gruppen.value.find((g) => g.id === f.gruppe_id)?.name || '?'}`
  return f.eintrag_id === aktuell.value.id ? `nur ${aktuell.value.name}` : `nur ${personen.value.find((p) => p.id === f.eintrag_id)?.name || 'eine Person'}`
}
function geltungWert(f) {
  if (f.geltung === 'gruppe') return 'gruppe:' + f.gruppe_id
  if (f.geltung === 'person') return 'person:' + f.eintrag_id
  return 'alle'
}
function geltungAus(wert) {
  if (wert.startsWith('gruppe:')) return { geltung: 'gruppe', gruppe_id: wert.slice(7) }
  if (wert.startsWith('person:')) return { geltung: 'person', eintrag_id: wert.slice(7) }
  return { geltung: 'alle' }
}

async function feldAendern(f, aenderung) {
  fehler.value = ''
  try { await register.updateFeld(f.id, aenderung); await nachVerwalten() } catch (e) { fehler.value = e.message; await nachVerwalten() }
}
async function feldUmbenennen(f, name) { if (name.trim() && name.trim() !== f.name) await feldAendern(f, { name: name.trim() }) }
async function feldOptionen(f, text) {
  const optionen = text.split(/[,;\n]/).map((o) => o.trim()).filter(Boolean)
  if (optionen.join('|') !== f.optionen.join('|')) await feldAendern(f, { optionen })
}
async function verschieben(i, richtung) {
  const ids = alleFelder.value.map((f) => f.id)
  const j = i + richtung
  if (j < 0 || j >= ids.length) return
  ;[ids[i], ids[j]] = [ids[j], ids[i]]
  fehler.value = ''
  try { await register.reihenfolge(props.subjectId, ids); await nachVerwalten() } catch (e) { fehler.value = e.message }
}
async function feldLoeschen(f) {
  const n = f.werte_anzahl
  const text = n
    ? `„${f.name}“ ist bei ${n} ${n === 1 ? T.value.einer : T.value.mehrere} ausgefüllt. Feld und diese Werte endgültig löschen?\n\nTipp: „Ausblenden“ behält die Werte.`
    : `Feld „${f.name}“ löschen?`
  if (!confirm(text)) return
  fehler.value = ''
  try {
    const { geloeschte_werte: weg } = await register.deleteFeld(f.id, n > 0)
    hinweis.value = `„${f.name}“ gelöscht${weg ? ` (${weg} ${weg === 1 ? 'Wert' : 'Werte'})` : ''}.`
    await nachVerwalten()
  } catch (e) { fehler.value = e.message }
}

const leer = () => ({ name: '', typ: 'text', geltung: 'alle', optionenText: '', mehrfach: false })
const neuesFeld = ref(leer())
const mehrfachMoeglich = computed(() => FELDTYPEN.find((t) => t.wert === neuesFeld.value.typ)?.mehrfach)
async function feldAnlegen() {
  fehler.value = ''
  const n = neuesFeld.value
  try {
    await register.createFeld({ subject_id: props.subjectId, name: n.name.trim(), typ: n.typ,
      bereich: props.bereich, ...geltungAus(n.geltung), optionen: n.optionenText.split(/[,;\n]/).map((o) => o.trim()).filter(Boolean),
      mehrfach: Boolean(mehrfachMoeglich.value && n.mehrfach) })
    hinweis.value = `Feld „${n.name.trim()}“ angelegt.`
    neuesFeld.value = leer()
    await nachVerwalten()
  } catch (e) { fehler.value = e.message }
}
const typTitel = (t) => FELDTYPEN.find((x) => x.wert === t)?.titel || t
</script>

<template>
  <Teleport to="body">
    <div class="fixed inset-0 z-50 bg-black/40 sm:grid sm:place-items-center sm:p-4" @click.self="schliessen">
      <div role="dialog" aria-modal="true" :aria-label="`${T.titel} ${aktuell.name}`"
        class="flex h-full w-full flex-col bg-theme text-theme-inv shadow-xl sm:h-auto sm:max-h-[90vh] sm:max-w-2xl sm:rounded-2xl sm:border sm:border-highlight">
        <header class="flex items-center gap-2 border-b border-highlight px-4 pb-2 pt-[max(0.5rem,env(safe-area-inset-top))]">
          <div class="min-w-0 flex-1">
            <p class="text-xs uppercase tracking-wide opacity-60">{{ modus === 'verwalten' ? 'Felder verwalten' : T.titel }}</p>
            <h2 class="break-words text-lg font-semibold leading-tight">{{ aktuell.name }}</h2>
          </div>
          <button v-if="modus === 'ausfuellen' && verlauf.length" type="button" class="btn btn-ghost !px-2 !py-2"
            :title="`Zurück zu ${verlauf[verlauf.length - 1].name}`" @click="zurueck">
            <AppIcon name="zurueck" class="h-4 w-4" /><span class="max-w-[7rem] truncate">{{ verlauf[verlauf.length - 1].name }}</span>
          </button>
          <button v-if="modus === 'verwalten'" type="button" class="btn btn-ghost !px-3 !py-2" @click="modus = 'ausfuellen'">
            <AppIcon name="zurueck" class="h-4 w-4" /> Zurück
          </button>
          <button type="button" class="grid h-10 w-10 place-items-center rounded-lg opacity-70 hover:bg-backdrop hover:opacity-100"
            aria-label="Schließen" title="Schließen" @click="schliessen">
            <AppIcon name="x" class="h-5 w-5" />
          </button>
        </header>

        <div class="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-4 py-3">
          <p v-if="laedt" class="leer">Lädt …</p>
          <template v-else-if="steckbrief">
            <!-- Ausfüllen -->
            <template v-if="modus === 'ausfuellen'">
              <section class="mb-4" aria-label="Gruppen">
                <p class="mb-1.5 text-sm font-medium">Gruppen</p>
                <div class="flex flex-wrap gap-1.5">
                  <button v-for="g in gruppen" :key="g.id" type="button" class="btn !rounded-full !px-3 !py-1"
                    :class="meineGruppen.has(g.id) ? 'btn-primary' : 'btn-outline'" :aria-pressed="meineGruppen.has(g.id)"
                    @click="gruppeUmschalten(g)">
                    <AppIcon v-if="meineGruppen.has(g.id)" name="haken" class="h-3.5 w-3.5" />{{ g.name }}
                  </button>
                  <form class="flex min-w-0 items-center gap-1.5" @submit.prevent="gruppeAnlegen">
                    <input v-model="neueGruppe" class="input !w-36 !rounded-full !py-1" placeholder="Neue Gruppe"
                      :aria-label="`Neue Gruppe, ${T.beispiel}`" />
                    <button v-if="neueGruppe.trim()" class="btn btn-primary !rounded-full !px-3 !py-1">Anlegen</button>
                  </form>
                </div>
              </section>

              <BeziehungenAbschnitt v-if="bereich === 'personen'" class="mb-4" :person="aktuell" :subject-id="subjectId"
                :personen="personen" @oeffnen="wechseln" @person-neu="personenLaden" @changed="emit('changed')" />

              <p v-if="bereich === 'orte'" class="mb-3 text-sm opacity-70">
                Koordinaten: {{ aktuell.lat != null ? `${aktuell.lat}, ${aktuell.lon}` : 'noch keine' }} (in der Liste unter dem Ort eintragen)
              </p>
              <div class="grid gap-4">
                <SteckbriefFeld v-for="f in sichtbareFelder" :key="f.id" :feld="f" :model-value="werte[f.id]"
                  :personen="personen" :orte="orte" :eigene-id="aktuell.id" :class="f.ausgeblendet ? 'opacity-60' : ''"
                  @update:model-value="setzeWert(f.id, $event)" />
              </div>

              <div class="mt-4 grid gap-1 text-xs opacity-70">
                <button v-if="ausgeblendetAnzahl" type="button" class="justify-self-start underline" @click="zeigeAusgeblendete = !zeigeAusgeblendete">
                  {{ zeigeAusgeblendete ? 'Ausgeblendete Felder verbergen' : `${ausgeblendetAnzahl} ausgeblendete ${ausgeblendetAnzahl === 1 ? 'Feld' : 'Felder'} zeigen` }}
                </button>
                <p v-if="steckbrief.verborgen">
                  {{ steckbrief.verborgen }} {{ steckbrief.verborgen === 1 ? 'Wert ist' : 'Werte sind' }} gespeichert, aber gerade
                  nicht sichtbar (Feld einer anderen Gruppe). Sie kommen wieder, wenn das Feld wieder gilt.
                </p>
              </div>
            </template>

            <!-- Verwalten -->
            <template v-else>
              <p class="mb-3 text-sm opacity-70">
                Gilt für {{ T.alle }}, eine Gruppe oder nur {{ bereich === 'orte' ? 'einen Ort' : 'eine Person' }}. Ausblenden behält die Werte.
              </p>
              <ol class="grid gap-2">
                <li v-for="(f, i) in alleFelder" :key="f.id" class="rounded-xl border border-highlight p-2.5" :class="f.ausgeblendet ? 'opacity-60' : ''">
                  <div class="flex items-center gap-1">
                    <input class="input min-w-0 flex-1 !px-2.5 !py-1.5 font-medium" :value="f.name" :aria-label="`Name des Feldes ${f.name}`"
                      @change="feldUmbenennen(f, $event.target.value)" @keydown.enter.prevent="$event.target.blur()" />
                    <button type="button" class="grid h-10 w-9 place-items-center rounded-lg hover:bg-backdrop disabled:opacity-30"
                      :disabled="i === 0" :aria-label="`${f.name} nach oben`" title="Nach oben" @click="verschieben(i, -1)">
                      <AppIcon name="chevron" class="h-4 w-4 rotate-180" />
                    </button>
                    <button type="button" class="grid h-10 w-9 place-items-center rounded-lg hover:bg-backdrop disabled:opacity-30"
                      :disabled="i === alleFelder.length - 1" :aria-label="`${f.name} nach unten`" title="Nach unten" @click="verschieben(i, 1)">
                      <AppIcon name="chevron" class="h-4 w-4" />
                    </button>
                    <button type="button" class="grid h-10 w-9 place-items-center rounded-lg text-rose-600 hover:bg-backdrop dark:text-rose-400"
                      :aria-label="`${f.name} löschen`" title="Löschen" @click="feldLoeschen(f)">
                      <AppIcon name="x" class="h-4 w-4" />
                    </button>
                  </div>
                  <div class="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs">
                    <span class="opacity-70">{{ typTitel(f.typ) }}{{ f.mehrfach ? ', mehrere' : '' }} · {{ f.werte_anzahl }} ausgefüllt</span>
                    <select class="input !w-auto max-w-full !px-2 !py-1 text-xs" :value="geltungWert(f)" :aria-label="`Gilt für (${f.name})`"
                      @change="feldAendern(f, geltungAus($event.target.value))">
                      <option value="alle">{{ T.giltAlle }}</option>
                      <option v-for="g in gruppen" :key="g.id" :value="'gruppe:' + g.id">Gruppe {{ g.name }}</option>
                      <option :value="'person:' + aktuell.id">Nur {{ aktuell.name }}</option>
                      <option v-if="f.geltung === 'person' && f.eintrag_id !== aktuell.id" :value="'person:' + f.eintrag_id">{{ geltungText(f) }}</option>
                    </select>
                    <button type="button" class="underline" @click="feldAendern(f, { ausgeblendet: !f.ausgeblendet })">
                      {{ f.ausgeblendet ? 'Einblenden' : 'Ausblenden' }}
                    </button>
                  </div>
                  <input v-if="f.typ === 'auswahl'" class="input mt-1.5 !px-2.5 !py-1.5 text-sm" :value="f.optionen.join(', ')"
                    :aria-label="`Möglichkeiten für ${f.name}`" placeholder="Möglichkeiten, mit Komma getrennt"
                    @change="feldOptionen(f, $event.target.value)" />
                </li>
              </ol>

              <form class="mt-5 grid gap-2 rounded-xl bg-backdrop p-3" @submit.prevent="feldAnlegen">
                <h3 class="text-sm font-semibold">Neues Feld</h3>
                <input v-model="neuesFeld.name" class="input" :placeholder="T.feldBsp" aria-label="Name des neuen Feldes" />
                <div class="grid gap-2 sm:grid-cols-2">
                  <select v-model="neuesFeld.typ" class="input" aria-label="Typ des neuen Feldes">
                    <option v-for="t in FELDTYPEN" :key="t.wert" :value="t.wert">{{ t.titel }}</option>
                  </select>
                  <select v-model="neuesFeld.geltung" class="input" aria-label="Für wen gilt das neue Feld?">
                    <option value="alle">{{ T.fuerAlle }}</option>
                    <option v-for="g in gruppen" :key="g.id" :value="'gruppe:' + g.id">Für die Gruppe {{ g.name }}</option>
                    <option :value="'person:' + aktuell.id">Nur für {{ aktuell.name }}</option>
                  </select>
                </div>
                <textarea v-if="neuesFeld.typ === 'auswahl'" v-model="neuesFeld.optionenText" class="input" rows="2"
                  placeholder="Möglichkeiten, mit Komma getrennt, z. B. Juda, Benjamin, Levi" aria-label="Möglichkeiten" />
                <label v-if="mehrfachMoeglich" class="flex items-center gap-2 text-sm">
                  <input v-model="neuesFeld.mehrfach" type="checkbox" class="h-5 w-5" /> Mehrere Werte erlauben
                </label>
                <button class="btn btn-primary justify-self-start" :disabled="!neuesFeld.name.trim()">Feld anlegen</button>
              </form>

              <section class="mt-5" aria-label="Gruppen verwalten">
                <h3 class="mb-2 text-sm font-semibold">Gruppen</h3>
                <p v-if="!gruppen.length" class="text-sm opacity-60">{{ T.leer }}</p>
                <ul class="grid gap-1.5">
                  <li v-for="g in gruppen" :key="g.id" class="flex items-center gap-1">
                    <input class="input min-w-0 flex-1 !px-2.5 !py-1.5" :value="g.name" :aria-label="`Name der Gruppe ${g.name}`"
                      @change="gruppeUmbenennen(g, $event.target.value)" @keydown.enter.prevent="$event.target.blur()" />
                    <span class="w-16 shrink-0 text-right text-xs opacity-60">{{ g.anzahl }} {{ g.anzahl === 1 ? T.einer : T.mehrere }}</span>
                    <button type="button" class="grid h-10 w-9 place-items-center rounded-lg text-rose-600 hover:bg-backdrop dark:text-rose-400"
                      :aria-label="`Gruppe ${g.name} löschen`" title="Gruppe löschen" @click="gruppeLoeschen(g)">
                      <AppIcon name="x" class="h-4 w-4" />
                    </button>
                  </li>
                </ul>
                <form class="mt-2 flex gap-2" @submit.prevent="gruppeAnlegen">
                  <input v-model="neueGruppe" class="input min-w-0 flex-1" :placeholder="`Neue Gruppe, ${T.beispiel}`" aria-label="Neue Gruppe" />
                  <button class="btn btn-outline" :disabled="!neueGruppe.trim()">Anlegen</button>
                </form>
              </section>
            </template>
          </template>
        </div>

        <footer class="border-t border-highlight px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-2">
          <p v-if="fehler" class="mb-2 text-sm text-rose-600 dark:text-rose-400" role="alert">{{ fehler }}</p>
          <p v-else-if="hinweis" class="mb-2 text-sm text-emerald-700 dark:text-emerald-400" role="status">{{ hinweis }}</p>
          <div v-if="modus === 'ausfuellen'" class="flex items-center gap-2">
            <button type="button" class="btn btn-ghost mr-auto !px-2" :disabled="laedt" @click="zuVerwalten">
              <AppIcon name="stift" class="h-4 w-4" /> Felder verwalten
            </button>
            <button type="button" class="btn btn-primary" :disabled="laedt || speichert || !geaendert" @click="speichern()">Speichern</button>
          </div>
          <div v-else class="flex justify-end">
            <button type="button" class="btn btn-primary" @click="modus = 'ausfuellen'">Fertig</button>
          </div>
        </footer>
      </div>
    </div>
  </Teleport>
</template>
