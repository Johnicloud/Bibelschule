<script setup>
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import RegisterTabs from './RegisterTabs.vue'
import AlphabetLeiste from './AlphabetLeiste.vue'
import SteckbriefDialog from './SteckbriefDialog.vue'
import LexikonUebernahme from './LexikonUebernahme.vue'
import { buchstabeVon, indexFuerBuchstabe, indexFuerPraefix } from '../../application/alphabet'
import EmptyState from '../ui/EmptyState.vue'
import AppIcon from '../ui/AppIcon.vue'
import { REGISTER_ARTEN, formatKoordinaten, kartenKachelUrl, kartenLink } from '../../application/registerService'
// Baustein „Export und Ansicht“ aus app-kern (Kopie, siehe src/app-kern/LIESMICH.md)
import ListenWerkzeug from '../../app-kern/export/ListenWerkzeug.vue'
import ListenAnsicht from '../../app-kern/export/ListenAnsicht.vue'
import ListenKopf from '../../app-kern/export/ListenKopf.vue'
import TrefferText from '../../app-kern/export/TrefferText.vue'
import { filtern, useListenFilter } from '../../app-kern/export/listenFilter'
import { useAnsicht } from '../../app-kern/composables/useAnsicht'
import { useBibeltext } from '../../composables/useBibeltext'

const props = defineProps({ subjectId: String })
const emit = defineEmits(['changed'])
const register = inject('register')
const { oeffneBibelstelle, offeneStelle } = useBibeltext()

const registers = ref([])
const selectedId = ref('')
const entries = ref([])
const passages = ref([])
const view = ref('name') // 'name' | 'bibel' | 'stellen'
const loaded = ref(false)
const loadError = ref('')
const createError = ref('')
const error = ref('')
const form = ref({ name: '', refs: '' }) // eine Zeile: Name, Stellen (Koordinaten/Steckbrief später am Eintrag)
const editingLocationId = ref('')
const editLocationValue = ref('')
const locationError = ref('')
const nameInput = ref(null)
const renaming = ref(false)
const renameValue = ref('')
const renameArt = ref('')
const editingId = ref('')
const editForm = ref({ name: '', refs: '' })
const editError = ref('')
const vorhandeneNamen = ref(new Set())

const storeKey = computed(() => `bibelschule.register.${props.subjectId}`)
const current = computed(() => registers.value.find((r) => r.id === selectedId.value) || null)
// Art des Registers: Koordinaten nur bei Orten, Steckbrief nur bei Personen, ins Lexikon Personen und Orte
const istOrte = computed(() => current.value?.art === 'orte')
const istPersonen = computed(() => current.value?.art === 'personen')
const lexikonFaehig = computed(() => istOrte.value || istPersonen.value)
const empty = computed(() => (view.value === 'stellen' ? !passages.value.length : !entries.value.length))
const focusName = () => nextTick(() => nameInput.value?.focus())
// Name im Register ist eindeutig (Groß/Klein egal) – bei Eingabe sofort zeigen, ob es ihn schon gibt
// (dann ergänzt das Eintragen nur die Stellen), verschwindet sobald die Eingabe nicht mehr passt.
const nameExistiertSchon = computed(() => vorhandeneNamen.value.has(form.value.name.trim().toLowerCase()))

async function ladenNamen() {
  if (!current.value) { vorhandeneNamen.value = new Set(); return }
  try { vorhandeneNamen.value = new Set((await register.entries(selectedId.value, 'name')).map((e) => e.name.toLowerCase())) }
  catch { /* Hinweis bleibt dann einfach aus */ }
}

// Das zuletzt benutzte Register des Fachs merkt sich der Browser.
function remember(id) { try { localStorage.setItem(storeKey.value, id) } catch { /* Speicher gesperrt */ } }
function recall() { try { return localStorage.getItem(storeKey.value) || '' } catch { return '' } }

async function loadRegisters(preferId = '') {
  try {
    registers.value = await register.registers(props.subjectId)
    loadError.value = ''
    const wanted = preferId || selectedId.value || recall()
    selectedId.value = registers.value.some((r) => r.id === wanted) ? wanted : registers.value[0]?.id || ''
  } catch (e) { loadError.value = e.message }
  loaded.value = true
}
async function loadEntries() {
  if (!current.value) { entries.value = []; passages.value = []; return }
  try {
    if (view.value === 'stellen') passages.value = await register.passages(selectedId.value)
    else entries.value = await register.entries(selectedId.value, view.value)
    loadError.value = ''
  } catch (e) { loadError.value = e.message }
}

async function createRegister(name) {
  createError.value = ''
  try {
    const r = await register.create(props.subjectId, name)
    await loadRegisters(r.id)
    emit('changed')
    focusName()
    return true
  } catch (e) { createError.value = e.message; return false }
}
function startRename() { renameValue.value = current.value.name; renameArt.value = current.value.art; renaming.value = true; error.value = '' }
async function saveRename() {
  error.value = ''
  try {
    await register.rename(selectedId.value, renameValue.value, renameArt.value)
    renaming.value = false
    await loadRegisters(selectedId.value)
  } catch (e) { error.value = e.message }
}
async function removeRegister() {
  const r = current.value
  const note = r.entry_count ? ` mit ${r.entry_count} ${r.entry_count === 1 ? 'Eintrag' : 'Einträgen'}` : ''
  if (!confirm(`Register „${r.name}“${note} löschen?`)) return
  await register.remove(r.id)
  selectedId.value = ''
  await loadRegisters()
  emit('changed')
}

async function add() {
  error.value = ''
  try {
    await register.add(selectedId.value, { ...form.value, koordinaten: '' })
    form.value = { name: '', refs: '' } // leert auch den Filter
    await Promise.all([loadRegisters(selectedId.value), loadEntries(), ladenNamen()]) // auch die Zahlen auf den Reitern
    emit('changed')
    focusName() // gleich der nächste Eintrag
  } catch (e) { error.value = e.message }
}
function startEditEntry(entry) {
  editingId.value = entry.id
  editForm.value = { name: entry.name, refs: entry.refs.map((r) => r.text).join('; ') }
  editError.value = ''
}
function cancelEditEntry() { editingId.value = '' }
async function saveEditEntry() {
  editError.value = ''
  try {
    await register.update(editingId.value, editForm.value)
    editingId.value = ''
    await Promise.all([loadRegisters(selectedId.value), loadEntries(), ladenNamen()])
    emit('changed')
  } catch (e) { editError.value = e.message }
}

function startLocation(entry) {
  editingLocationId.value = entry.id
  editLocationValue.value = formatKoordinaten(entry)
  locationError.value = ''
}
async function saveLocation(entry) {
  locationError.value = ''
  try {
    const updated = await register.setLocation(entry.id, editLocationValue.value)
    Object.assign(entry, updated)
    editingLocationId.value = ''
  } catch (e) { locationError.value = e.message }
}
async function removeEntry(entry) {
  const n = entry.beziehungen_anzahl
  const mit = (entry.steckbrief_anzahl ? ` Der Steckbrief (${entry.steckbrief_anzahl} ${entry.steckbrief_anzahl === 1 ? 'Feld' : 'Felder'}) wird mit gelöscht.` : '')
    + (n ? ` ${n} ${n === 1 ? 'Beziehung' : 'Beziehungen'} zu anderen Personen ${n === 1 ? 'wird' : 'werden'} mit gelöscht.` : '')
  if (!confirm(`„${entry.name}“ aus dem Register löschen?${mit}`)) return
  await register.removeEntry(entry.id)
  await Promise.all([loadRegisters(selectedId.value), loadEntries(), ladenNamen()])
  emit('changed')
}
// Bibelstelle antippen: Text der Stelle im Register lesen (Textbibel), nicht mehr das PDF laden.
// Das PDF gibt es nur noch über den kleinen Link „PDF-Seite öffnen“ im Leser.
function inBibelOeffnen(text) { oeffneBibelstelle(text) }

// Das Namensfeld filtert die Liste darunter (ganzer Text, Umlaute/Groß-Klein egal, ein Tippfehler erlaubt):
// so sieht man vor dem Eintragen, ob es den Namen schon gibt. Leeres Feld = ganze Liste.
const suche = computed(() => form.value.name)
const { sichtbar: sichtbareEintraege, aktiv: filterAktiv, exakt: filterExakt } = useListenFilter(entries, suche)
const sichtbareStellen = computed(() => filtern(passages.value, suche.value, { text: (p) => [p.text, ...p.entries.map((e) => e.name)] }))
const sichtbarAnzahl = computed(() => (view.value === 'stellen' ? sichtbareStellen.value.length : sichtbareEintraege.value.length))
const gibtEsSchon = computed(() => nameExistiertSchon.value || filterExakt.value)

// Fester Kopf (Formular + Werkzeugleiste) unter der Kopfleiste der App (h-14 = 56 px); Gruppen-Überschriften
// und Sprünge landen darunter.
const KOPFLEISTE = 56
const kopfHoehe = ref(0)
const stickyOben = computed(() => `${KOPFLEISTE + kopfHoehe.value}px`)
const stellenInput = ref(null)
// Gruppen: alphabetisch je Anfangsbuchstabe, „nach Bibelstelle“ je Buch und Kapitel. Beim Filtern keine Gruppen
// (dann stehen die besten Treffer oben).
const eintragGruppe = computed(() => (view.value === 'name' && !filterAktiv.value ? (e) => buchstabeVon(e.name) : null))
const stellenGruppe = computed(() => (filterAktiv.value ? null : (p) => p.text.replace(/,.*$/, '').trim()))
function stellenTitel(schluessel, p) {
  const kapitel = schluessel.match(/\s(\d+)$/)?.[1]
  return kapitel && p.book_name ? `${p.book_name} ${kapitel}` : schluessel
}
// Liste: ein Eintrag je Zeile über die volle Breite (Name und Stellen nebeneinander, Symbole rechts),
// Kacheln: Kästen im Raster.
function eintragZeile(e) {
  if (ansicht.value === 'kacheln') return 'panel relative h-full !gap-1.5 !px-3 !py-2 transition-shadow'
  const rechts = editingId.value === e.id || auswaehlen.value ? 'pr-3' : lexikonFaehig.value ? 'pr-[128px]' : 'pr-[88px]'
  return `relative flex min-h-[44px] flex-wrap items-center gap-x-3 gap-y-1 py-1.5 pl-3 transition-shadow ${rechts}`
}
const gruppeRefs = new Map()
const merkeGruppe = (el, k) => (el ? gruppeRefs.set(k, el) : gruppeRefs.delete(k))

// Liste oder Kacheln (je Gerät gemerkt) und Export dessen, was gerade angezeigt wird (Sortierung wie am Bildschirm).
const ansicht = useAnsicht('bibelschule.register')
const SORTIERUNG = { name: 'alphabetisch', bibel: 'nach Bibelreihenfolge', stellen: 'nach Bibelstelle' }
const exportDaten = computed(() => {
  const basis = { app: 'Bibelschule', titel: `Register ${current.value?.name || ''}`, untertitel: SORTIERUNG[view.value],
    liste: ['Register', current.value?.name || '', view.value === 'name' ? '' : SORTIERUNG[view.value]] }
  if (view.value === 'stellen') {
    return { ...basis, merkSchluessel: 'bibelschule.register.stellen', einheit: ['Stelle', 'Stellen'], zeilen: sichtbareStellen.value, spalten: [
      { key: 'stelle', titel: 'Bibelstelle', wert: (p) => p.text },
      { key: 'namen', titel: 'Namen', wert: (p) => p.entries.map((e) => e.name) },
    ] }
  }
  const spalten = [
    { key: 'name', titel: 'Name', wert: (e) => e.name },
    { key: 'stellen', titel: 'Bibelstellen', option: 'Bibelstellen', optional: true, wert: (e) => e.refs.map((r) => r.text) },
  ]
  if (istPersonen.value && entries.value.some((e) => e.beziehungen_anzahl)) {
    spalten.push({ key: 'beziehungen', titel: 'Beziehungen', option: 'Beziehungen', optional: true, standard: false,
      wert: (e) => beziehungsTexte.value[e.id] || '' })
  }
  if (istOrte.value && entries.value.some((e) => e.lat != null)) {
    spalten.push({ key: 'koordinaten', titel: 'Koordinaten', option: 'Koordinaten', optional: true, standard: false,
      wert: (e) => (e.lat != null ? `${e.lat}, ${e.lon}` : '') })
  }
  return { ...basis, merkSchluessel: 'bibelschule.register', zeilen: sichtbareEintraege.value, spalten }
})

// Nach dem Steckbrief: Einträge und Zahlen neu (eine Beziehung kann eine neue Person angelegt haben)
function nachSteckbrief() { Promise.all([loadRegisters(selectedId.value), loadEntries(), ladenNamen()]); emit('changed') }

// Beziehungen je Person als Text („Ehefrau: Sara; Kinder: Isaak“) für die optionale Export-Spalte
const beziehungsTexte = ref({})
watch([entries, istPersonen], async () => {
  if (!istPersonen.value || !entries.value.some((e) => e.beziehungen_anzahl)) { beziehungsTexte.value = {}; return }
  try { beziehungsTexte.value = await register.beziehungsTexte(props.subjectId) } catch { beziehungsTexte.value = {} }
})

// Steckbrief (nur Personen) und Übernahme ins Lexikon (Personen und Orte, einzeln oder als Auswahl)
const steckbriefEintrag = ref(null)
const auswaehlen = ref(false)
const ausgewaehlt = ref(new Set())
const lexikonEintraege = ref(null)
function auswahlUmschalten(e) {
  const s = new Set(ausgewaehlt.value)
  s.has(e.id) ? s.delete(e.id) : s.add(e.id)
  ausgewaehlt.value = s
}
function alleAuswaehlen() {
  ausgewaehlt.value = ausgewaehlt.value.size === sichtbareEintraege.value.length ? new Set() : new Set(sichtbareEintraege.value.map((e) => e.id))
}
function auswahlBeenden() { auswaehlen.value = false; ausgewaehlt.value = new Set() }
function insLexikon(liste) { lexikonEintraege.value = liste }
function lexikonFertig() { auswahlBeenden() }

// Buchstaben-Sprung (nur in der alphabetischen Ansicht): A–Z-Leiste am Rand und am Desktop Tippen
// eines Buchstabens, solange kein Eingabefeld den Fokus hat. Schnell getippte Buchstaben gelten als Präfix („Ch“).
const sprungAktiv = computed(() => view.value === 'name' && sichtbareEintraege.value.length > 0 && !loadError.value)
const vorhandeneBuchstaben = computed(() => new Set(sichtbareEintraege.value.map((e) => buchstabeVon(e.name))))
const eintragRefs = new Map()
const markiertId = ref('')
const praefix = ref('')
let praefixTimer = 0
let markTimer = 0

function zuEintrag(index, sanft = true) {
  const e = sichtbareEintraege.value[index]
  const el = e && eintragRefs.get(e.id)
  if (!el) return
  el.scrollIntoView({ block: 'start', behavior: sanft ? 'smooth' : 'auto' })
  markiertId.value = e.id
  clearTimeout(markTimer)
  markTimer = setTimeout(() => { markiertId.value = '' }, 1200)
}
// Mit Gruppen springt die Leiste auf die Buchstaben-Überschrift, beim Filtern auf den ersten passenden Eintrag.
function zuBuchstabe(b, sanft) {
  const namen = sichtbareEintraege.value.map((e) => e.name)
  const i = indexFuerBuchstabe(namen, b)
  const ueberschrift = i >= 0 && eintragGruppe.value && gruppeRefs.get(buchstabeVon(namen[i]))
  if (ueberschrift) ueberschrift.scrollIntoView({ block: 'start', behavior: sanft ? 'smooth' : 'auto' })
  else zuEintrag(i, sanft)
}

function istEingabe(el) {
  return el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))
}
function taste(ev) {
  if (!sprungAktiv.value || ev.ctrlKey || ev.metaKey || ev.altKey || ev.isComposing) return
  if (istEingabe(ev.target) || istEingabe(document.activeElement) || editingId.value || editingLocationId.value) return
  if (steckbriefEintrag.value || lexikonEintraege.value || offeneStelle.value) return
  if (ev.key.length !== 1 || !/\p{L}/u.test(ev.key)) return
  ev.preventDefault()
  praefix.value += ev.key
  clearTimeout(praefixTimer)
  praefixTimer = setTimeout(() => { praefix.value = '' }, 900)
  zuEintrag(indexFuerPraefix(sichtbareEintraege.value.map((e) => e.name), praefix.value))
}
onMounted(() => window.addEventListener('keydown', taste))
onBeforeUnmount(() => { window.removeEventListener('keydown', taste); clearTimeout(praefixTimer); clearTimeout(markTimer) })

watch(selectedId, (id) => { if (id) remember(id); renaming.value = false; error.value = ''; auswahlBeenden(); loadEntries(); ladenNamen() })
watch(view, (v) => { if (v === 'stellen') auswahlBeenden() })
watch(view, loadEntries)
onMounted(() => loadRegisters())
</script>

<template>
  <p v-if="loadError && !registers.length" class="text-sm text-rose-600 dark:text-rose-400">{{ loadError }}</p>
  <template v-else-if="loaded">
    <RegisterTabs v-model="selectedId" :registers="registers" :creator="createRegister" :error="createError" />

    <EmptyState v-if="!current" class="mt-6" title="Noch kein Register"
      text="Lege ein Register an, zum Beispiel Namen oder Orte. Du kannst beliebig viele anlegen.">
      <div class="flex flex-wrap justify-center gap-2">
        <button class="btn btn-primary" @click="createRegister('Namen')">Namen anlegen</button>
        <button class="btn btn-outline" @click="createRegister('Orte')">Orte anlegen</button>
      </div>
    </EmptyState>

    <template v-else>
      <div class="mt-6 flex flex-wrap items-center gap-2">
        <template v-if="!renaming">
          <h2 class="mr-auto text-lg font-semibold">{{ current.name }}
            <span class="ml-1 align-middle text-xs font-normal opacity-60">{{ REGISTER_ARTEN.find((a) => a.wert === current.art)?.titel }}</span>
          </h2>
          <button class="btn btn-ghost !py-1.5" @click="startRename">Umbenennen</button>
          <button class="btn btn-danger !py-1.5" @click="removeRegister">Register löschen</button>
        </template>
        <form v-else class="flex w-full flex-wrap items-center gap-2" @submit.prevent="saveRename">
          <input v-model="renameValue" class="input min-w-0 flex-1" aria-label="Neuer Name des Registers" @keydown.esc="renaming = false" />
          <select v-model="renameArt" class="input !w-auto" aria-label="Art des Registers" title="Art: Koordinaten nur bei Orten, Steckbrief nur bei Personen">
            <option v-for="a in REGISTER_ARTEN" :key="a.wert" :value="a.wert">{{ a.titel }}</option>
          </select>
          <button class="btn btn-primary">Speichern</button>
          <button type="button" class="btn btn-ghost" @click="renaming = false">Abbrechen</button>
        </form>
      </div>

      <!-- Fester Kopf: eine Zeile zum Eintragen (Name filtert die Liste) und die Werkzeugleiste. Am Handy klappt er
           beim Scrollen auf Name + „+“ zusammen; „+“ zeigt das Feld für die Bibelstellen. -->
      <ListenKopf v-slot="{ kompakt, aufklappen }" v-model:hoehe="kopfHoehe" :oben="KOPFLEISTE" class="-mx-4 mb-3 mt-3 px-4 py-2">
        <form class="flex flex-wrap items-center gap-2" @submit.prevent="add">
          <div class="relative min-w-0 flex-[1_1_10rem]">
            <input ref="nameInput" v-model="form.name" class="input" :class="gibtEsSchon ? '!pr-[6.5rem]' : ''" placeholder="Name oder Begriff"
              aria-label="Name oder Begriff (filtert die Liste)" autocomplete="off" enterkeyhint="done" @keydown.esc="form.name = ''" />
            <span v-if="gibtEsSchon" class="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 rounded-md bg-amber-100 px-1.5 py-0.5 text-[11px] text-amber-800 dark:bg-amber-500/20 dark:text-amber-200"
              title="Eintragen ergänzt nur die Stellen">gibt es schon</span>
          </div>
          <input v-if="!kompakt || form.refs" ref="stellenInput" v-model="form.refs" class="input min-w-0 flex-[2_1_14rem]"
            placeholder="Bibelstellen, z. B. 1Mo 12,1-3; Hebr 11,8" aria-label="Bibelstellen (mehrere mit Semikolon)" autocomplete="off" />
          <button v-else type="button" class="btn btn-outline !px-3.5 text-lg leading-none" title="Bibelstellen eingeben"
            aria-label="Feld für Bibelstellen zeigen" @click="aufklappen(); nextTick(() => stellenInput?.focus())">+</button>
          <button class="btn btn-primary">Eintragen</button>
        </form>
        <p v-if="error" class="mt-1 text-sm text-rose-600 dark:text-rose-400">{{ error }}</p>

        <ListenWerkzeug v-model:ansicht="ansicht" :exportieren="empty ? null : exportDaten" :kompakt="kompakt" class="mt-2">
          <span v-if="!kompakt" class="mr-auto text-sm text-slate-500 dark:text-slate-400">
            <template v-if="filterAktiv">{{ sichtbarAnzahl }} von </template>{{ current.entry_count }} {{ current.entry_count === 1 ? 'Eintrag' : 'Einträge' }}
          </span>
          <button v-if="lexikonFaehig && view !== 'stellen' && !empty" type="button" class="btn !py-2"
            :class="[auswaehlen ? 'btn-primary' : 'btn-outline', kompakt ? '!px-3' : '']" :aria-pressed="auswaehlen"
            title="Ins Lexikon" @click="auswaehlen ? auswahlBeenden() : (auswaehlen = true)">
            <AppIcon name="glossar" class="h-4 w-4" /> <span :class="kompakt ? 'sr-only' : ''">Ins Lexikon</span>
          </button>
          <select v-model="view" class="input !w-auto" :class="kompakt ? 'min-w-0 flex-1 !py-2 !pl-2.5 text-sm' : ''" aria-label="Sortierung">
            <option value="name">Alphabetisch</option>
            <option value="bibel">Nach Bibelreihenfolge</option>
            <option value="stellen">Nach Bibelstelle</option>
          </select>
        </ListenWerkzeug>
        <div v-if="auswaehlen" class="mt-2 flex flex-wrap items-center gap-2 rounded-xl border border-highlight bg-theme px-3 py-2 shadow-sm">
          <span class="mr-auto text-sm">{{ ausgewaehlt.size ? `${ausgewaehlt.size} ausgewählt` : 'Einträge antippen, die ins Lexikon sollen' }}</span>
          <button type="button" class="btn btn-ghost !px-2.5 !py-1.5" @click="alleAuswaehlen">{{ ausgewaehlt.size === entries.length ? 'Keine' : 'Alle' }}</button>
          <button type="button" class="btn btn-primary !px-3 !py-1.5" :disabled="!ausgewaehlt.size"
            @click="insLexikon(entries.filter((e) => ausgewaehlt.has(e.id)))">Übernehmen …</button>
        </div>
      </ListenKopf>

      <p v-if="loadError" class="text-sm text-rose-600 dark:text-rose-400">{{ loadError }}</p>
      <EmptyState v-else-if="empty" title="Noch keine Einträge in diesem Register"
        text="Trage oben einen Namen mit seinen Bibelstellen ein." />
      <p v-else-if="filterAktiv && !sichtbarAnzahl" class="px-1 py-4 text-sm text-slate-500 dark:text-slate-400">
        Kein Eintrag passt zu „{{ form.name.trim() }}“. „Eintragen“ legt ihn neu an.
      </p>

      <ListenAnsicht v-else-if="view !== 'stellen'" :eintraege="sichtbareEintraege" :ansicht="ansicht"
        :gruppe="eintragGruppe" :gruppe-ref="merkeGruppe" :sticky-oben="stickyOben"
        liste-klasse="panel !gap-0 divide-y divide-slate-200 !p-0 dark:divide-slate-800"
        :eintrag-ref="(el, e) => (el ? eintragRefs.set(e.id, el) : eintragRefs.delete(e.id))"
        :eintrag-klasse="(e) => [eintragZeile(e), markiertId === e.id ? 'ring-2 ring-inset ring-primary' : '']">
        <template #eintrag="{ eintrag: e }">
          <template v-if="editingId !== e.id">
            <!-- Kompakt: Symbole statt Knopf-Text, Tippfläche trotzdem 40×40 px. Liste: Symbole rechts neben dem Namen
                 (absolut, die Zeile wird nicht höher). Kacheln: Symbole unten, damit der Name die ganze Breite hat. -->
            <label v-if="auswaehlen" class="-mx-1 -my-1 flex min-w-0 cursor-pointer items-start gap-2 rounded-lg px-1 py-1">
              <input type="checkbox" class="mt-0.5 h-5 w-5 shrink-0 accent-teal-600" :checked="ausgewaehlt.has(e.id)"
                :aria-label="`${e.name} auswählen`" @change="auswahlUmschalten(e)" />
              <TrefferText class="min-w-0 break-words font-semibold" :text="e.name" :suche="suche" />
            </label>
            <TrefferText v-else class="min-w-0 break-words font-semibold" :text="e.name" :suche="suche" />
            <div v-if="e.refs.length" class="flex flex-wrap gap-1.5">
              <button v-for="r in e.refs" :key="r.text" type="button" :title="`${r.book_name} – in der Bibel öffnen`"
                class="rounded-lg bg-teal-50 px-2 py-0.5 text-sm tabular-nums text-teal-800 transition hover:bg-teal-100 dark:bg-teal-500/10 dark:text-teal-300 dark:hover:bg-teal-500/20"
                @click="inBibelOeffnen(r.text)">
                {{ r.text }}
              </button>
            </div>

            <template v-if="istOrte">
            <form v-if="editingLocationId === e.id" class="flex basis-full items-center gap-2" @submit.prevent="saveLocation(e)">
              <input v-model="editLocationValue" class="input !py-1 text-sm" placeholder="Breite, Länge (leer = löschen)"
                aria-label="Koordinaten" />
              <button class="btn btn-primary !px-2.5 !py-1">Speichern</button>
              <button type="button" class="btn btn-ghost !px-2.5 !py-1" @click="editingLocationId = ''">Abbrechen</button>
            </form>
            <template v-else-if="e.lat != null">
              <a :href="kartenLink(e.lat, e.lon)" target="_blank" rel="noopener" class="block self-start"
                title="In OpenStreetMap öffnen">
                <img :src="kartenKachelUrl(e.lat, e.lon)" alt="" width="256" height="256" loading="lazy"
                  class="h-32 w-32 rounded-lg object-cover" />
              </a>
              <p class="-mt-1 text-[10px] text-slate-400 dark:text-slate-500">© OpenStreetMap-Mitwirkende</p>
              <button type="button" class="self-start text-xs text-slate-500 underline hover:text-primary dark:text-slate-400"
                @click="startLocation(e)">
                {{ e.lat }}, {{ e.lon }} – ändern
              </button>
            </template>
            <button v-else type="button" class="self-start text-xs text-slate-500 underline hover:text-primary dark:text-slate-400"
              @click="startLocation(e)">
              Koordinaten eintragen
            </button>
            <p v-if="locationError && editingLocationId === e.id" class="mt-1 text-xs text-rose-600 dark:text-rose-400">
              {{ locationError }}
            </p>
            </template>
            <span v-if="!auswaehlen" class="flex" :class="ansicht === 'liste' ? 'absolute right-1 top-1/2 -translate-y-1/2' : 'mt-auto -mb-1.5 -mr-2 self-end'">
              <button v-if="istPersonen || istOrte" type="button" class="relative grid h-10 w-10 place-items-center rounded-lg text-slate-500 transition hover:bg-slate-100 hover:text-primary dark:text-slate-400 dark:hover:bg-slate-800"
                :class="e.steckbrief_anzahl ? '!text-teal-700 dark:!text-teal-300' : ''"
                :title="`${istOrte ? 'Ortsbeschreibung' : 'Steckbrief'}${e.steckbrief_anzahl ? ` (${e.steckbrief_anzahl} ausgefüllt)` : ''}`"
                :aria-label="`${istOrte ? 'Ortsbeschreibung' : 'Steckbrief'} von ${e.name}`" @click="steckbriefEintrag = e">
                <AppIcon :name="istOrte ? 'notizen' : 'adressbuch'" class="h-[18px] w-[18px]" />
                <span v-if="e.steckbrief_anzahl" class="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-teal-600" aria-hidden="true" />
              </button>
              <button type="button" class="grid h-10 w-10 place-items-center rounded-lg text-slate-500 transition hover:bg-slate-100 hover:text-primary dark:text-slate-400 dark:hover:bg-slate-800"
                title="Bearbeiten" :aria-label="`${e.name} bearbeiten`" @click="startEditEntry(e)">
                <AppIcon name="stift" class="h-[18px] w-[18px]" />
              </button>
              <button type="button" class="grid h-10 w-10 place-items-center rounded-lg text-rose-600 transition hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-500/10"
                title="Löschen" :aria-label="`${e.name} löschen`" @click="removeEntry(e)">
                <AppIcon name="x" class="h-[18px] w-[18px]" />
              </button>
            </span>
          </template>
          <form v-else class="grid w-full gap-2" @submit.prevent="saveEditEntry">
            <input v-model="editForm.name" class="input" placeholder="Name oder Begriff" :aria-label="`Name für ${e.name}`" />
            <input v-model="editForm.refs" class="input" placeholder="Bibelstellen, z. B. 1Mo 12,1-3; Hebr 11,8" :aria-label="`Bibelstellen für ${e.name}`" />
            <div class="flex gap-2">
              <button class="btn btn-primary !py-1.5">Speichern</button>
              <button type="button" class="btn btn-ghost !py-1.5" @click="cancelEditEntry">Abbrechen</button>
            </div>
            <p v-if="editError" class="text-sm text-rose-600 dark:text-rose-400">{{ editError }}</p>
          </form>
        </template>
      </ListenAnsicht>

      <!-- Nach Bibelstelle: gruppiert nach Buch und Kapitel (Überschrift bleibt beim Scrollen oben). Liste = kompakte
           Zeilen, Kacheln = Kästen. Die Stelle öffnet die Textbibel. -->
      <ListenAnsicht v-else :eintraege="sichtbareStellen" :ansicht="ansicht" schluessel="text" :gruppe="stellenGruppe"
        :gruppen-titel="stellenTitel" :sticky-oben="stickyOben" liste-klasse="panel !gap-0 divide-y divide-slate-200 !p-0 dark:divide-slate-800"
        :eintrag-klasse="ansicht === 'kacheln' ? 'panel h-full !gap-1 !px-3 !py-2' : 'flex items-baseline gap-3 px-3 py-1.5'">
        <template #eintrag="{ eintrag: p }">
          <button type="button" class="shrink-0 text-left font-medium tabular-nums text-primary hover:underline"
            :class="ansicht === 'liste' ? 'w-28' : 'self-start'" :title="`${p.book_name} – lesen`" @click="inBibelOeffnen(p.text)">
            <TrefferText :text="p.text" :suche="suche" />
          </button>
          <span class="flex min-w-0 flex-wrap gap-x-3 gap-y-0.5 text-sm">
            <TrefferText v-for="e in p.entries" :key="e.id" :text="e.name" :suche="suche" />
          </span>
        </template>
      </ListenAnsicht>
      <SteckbriefDialog v-if="steckbriefEintrag" :entry="steckbriefEintrag" :subject-id="subjectId" :bereich="current.art"
        @close="steckbriefEintrag = null" @changed="nachSteckbrief" />
      <LexikonUebernahme v-if="lexikonEintraege" :eintraege="lexikonEintraege" :subject-id="subjectId"
        @close="lexikonEintraege = null" @done="lexikonFertig" />
      <AlphabetLeiste v-if="sprungAktiv" :vorhanden="vorhandeneBuchstaben" :hinweis="praefix ? praefix[0].toUpperCase() + praefix.slice(1) : ''" @springen="zuBuchstabe" />
    </template>
  </template>
</template>
