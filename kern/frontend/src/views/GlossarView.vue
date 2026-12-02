<script setup>
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppIcon from '../components/ui/AppIcon.vue'
import EmptyState from '../components/ui/EmptyState.vue'
import StellenSuche from '../components/glossar/StellenSuche.vue'
import AlphabetLeiste from '../components/register/AlphabetLeiste.vue'
import ListenKopf from '../app-kern/export/ListenKopf.vue'
import ListenWerkzeug from '../app-kern/export/ListenWerkzeug.vue'
import ListenAnsicht from '../app-kern/export/ListenAnsicht.vue'
import { useMerker } from '../app-kern/composables/useAnsicht'
import { useBibeltext } from '../composables/useBibeltext'
import { buchstabeVon, indexFuerBuchstabe } from '../application/alphabet'
import { ALLE, BEGRIFF, FESTE_KATEGORIEN, anzahlen, gruppenSchluessel, kategorieTitel, kategorieVon, lexikonListe,
  rangFunktion } from '../application/lexikonKategorien'

const glossar = inject('glossar')
const register = inject('register')
const subjects = inject('subjects')

const liste = ref([])
const loadError = ref('')
const suche = ref('')

// Verknüpfung zu Register-Einträgen (Namen/Orte/Völker je Fach): Anzeigename wird nicht mitgeliefert (der
// Dienst kennt nur subject_id/register_id/eintrag_id), darum hier lazy aufgelöst und zwischengespeichert.
const subjectNamen = ref({})
const verweisLabels = ref({})
const registerCache = {}   // subject_id -> Registers dieses Fachs
const eintraegeCache = {}  // register_id -> Einträge dieses Registers

async function labelsAufloesen() {
  for (const e of liste.value) {
    for (const v of e.register_verweise || []) {
      if (verweisLabels.value[v.id]) continue
      try {
        if (!registerCache[v.subject_id]) registerCache[v.subject_id] = await register.registers(v.subject_id)
        const reg = registerCache[v.subject_id].find((r) => r.id === v.register_id)
        if (!eintraegeCache[v.register_id]) eintraegeCache[v.register_id] = await register.entries(v.register_id)
        const re = eintraegeCache[v.register_id].find((x) => x.id === v.eintrag_id)
        verweisLabels.value = { ...verweisLabels.value, [v.id]:
          re ? `${re.name} (${reg?.name || 'Register'}, ${subjectNamen.value[v.subject_id] || 'Fach'})` : 'nicht mehr gefunden' }
      } catch { verweisLabels.value = { ...verweisLabels.value, [v.id]: 'nicht mehr gefunden' } }
    }
  }
}

// Verknüpfen-Picker: Fach wählen -> dessen Register -> dessen Einträge, je ein Dropdown, das nächste erst
// mit Inhalt sobald das vorige gewählt ist.
const verknuepfenBeiId = ref(null)
const verknuepfenFach = ref('')
const verknuepfenRegisterListe = ref([])
const verknuepfenRegister = ref('')
const verknuepfenEintragListe = ref([])
const verknuepfenEintrag = ref('')
const verknuepfenFehler = ref('')

function verknuepfenOeffnen(eintragId) {
  verknuepfenBeiId.value = eintragId
  verknuepfenFach.value = ''
  verknuepfenRegisterListe.value = []
  verknuepfenRegister.value = ''
  verknuepfenEintragListe.value = []
  verknuepfenEintrag.value = ''
  verknuepfenFehler.value = ''
}
async function verknuepfenFachGewaehlt() {
  verknuepfenRegister.value = ''
  verknuepfenEintragListe.value = []
  verknuepfenEintrag.value = ''
  verknuepfenRegisterListe.value = verknuepfenFach.value ? await register.registers(verknuepfenFach.value) : []
}
async function verknuepfenRegisterGewaehlt() {
  verknuepfenEintrag.value = ''
  verknuepfenEintragListe.value = verknuepfenRegister.value ? await register.entries(verknuepfenRegister.value) : []
}
async function verknuepfenSpeichern() {
  verknuepfenFehler.value = ''
  try {
    const art = verknuepfenRegisterListe.value.find((r) => r.id === verknuepfenRegister.value)?.art || ''
    await glossar.registerVerweisHinzufuegen(verknuepfenBeiId.value, verknuepfenFach.value, verknuepfenRegister.value, verknuepfenEintrag.value, art)
    verknuepfenBeiId.value = null
    await load()
  } catch (e) { verknuepfenFehler.value = e.message }
}
async function verweisEntfernen(eintragId, verweisId) {
  await glossar.registerVerweisEntfernen(eintragId, verweisId)
  await load()
}

// --- Kategorien: Person, Ort, Begriff und eigene (Regeln in application/lexikonKategorien.js) ---
const NEU = '__neu__'
const kategorien = ref(FESTE_KATEGORIEN)
const wahl = useMerker('bibelschule.lexikon.kategorie', ALLE, (w) => typeof w === 'string')      // je Gerät
const nachKategorie = useMerker('bibelschule.lexikon.nachKategorie', true, (w) => typeof w === 'boolean')
const zahlen = computed(() => anzahlen(liste.value, kategorien.value))
const titel = (k) => kategorieTitel(kategorien.value, k)
const einzahl = (k) => kategorien.value.find((x) => x.schluessel === k)?.name || 'Begriff'
const aktuelleKategorie = computed(() => kategorien.value.find((k) => k.schluessel === wahl.value))

async function kategorienLaden() {
  try { kategorien.value = await glossar.kategorien() } catch { kategorien.value = FESTE_KATEGORIEN }
  if (wahl.value !== ALLE && !kategorien.value.some((k) => k.schluessel === wahl.value)) wahl.value = ALLE
}

// Eigene Kategorie anlegen (Reiter „+“) bzw. löschen (Einträge werden wieder Begriffe)
const neueKategorieOffen = ref(false)
const neueKategorieName = ref('')
const kategorieFehler = ref('')
const neueKategorieFeld = ref(null)
function neueKategorieOeffnen() {
  neueKategorieOffen.value = true
  nextTick(() => neueKategorieFeld.value?.focus())
}
async function kategorieAnlegen(name) {
  const k = await glossar.kategorieAnlegen(name.trim())
  await kategorienLaden()
  return k.schluessel
}
async function neueKategorieSpeichern() {
  kategorieFehler.value = ''
  if (!neueKategorieName.value.trim()) { neueKategorieOffen.value = false; return }
  try {
    wahl.value = await kategorieAnlegen(neueKategorieName.value)
    neueKategorieName.value = ''
    neueKategorieOffen.value = false
  } catch (e) { kategorieFehler.value = e.message }
}
async function kategorieLoeschen(k) {
  if (!confirm(`Kategorie „${k.name}“ löschen? Ihre ${zahlen.value[k.schluessel] || 0} Einträge werden wieder Begriffe.`)) return
  kategorieFehler.value = ''
  try {
    await glossar.kategorieLoeschen(k.schluessel)
    wahl.value = ALLE
    await Promise.all([kategorienLaden(), load()])
  } catch (e) { kategorieFehler.value = e.message }
}

// Ein Klick (Auswahl am Eintrag) stellt nur die Kategorie um.
const kategorieSpeichertId = ref('')
async function kategorieUmstellen(e, k) {
  if (k === NEU) {
    const name = prompt('Name der neuen Kategorie, z. B. Volk oder Gegenstand')
    if (!name?.trim()) return
    try { k = await kategorieAnlegen(name) } catch (err) { kategorieFehler.value = err.message; return }
  }
  if (k === kategorieVon(e)) return
  kategorieSpeichertId.value = e.id
  try {
    const neu = await glossar.kategorieSetzen(e.id, k)
    liste.value = liste.value.map((x) => (x.id === e.id ? { ...x, kategorie: neu.kategorie } : x))
  } catch (err) { kategorieFehler.value = err.message }
  finally { kategorieSpeichertId.value = '' }
}
// Formular: „Neue Kategorie …“ legt sie beim Speichern an.
async function formKategorie(f) {
  return f.kategorie === NEU ? kategorieAnlegen(f.neueKategorie || '') : f.kategorie
}

const blank = () => ({ wort: '', transliteration: '', erklaerung: '', stellenText: '',
  kategorie: wahl.value !== ALLE ? wahl.value : BEGRIFF, neueKategorie: '' })
const anlegen = ref(false)
const form = ref(blank())
const error = ref('')

const bearbeitetId = ref(null)
const editForm = ref(blank())
const editError = ref('')
const speichert = ref(false)


async function load() {
  try {
    liste.value = await glossar.eintraege()
    if (!Object.keys(subjectNamen.value).length) {
      subjectNamen.value = Object.fromEntries((await subjects.list()).map((f) => [f.id, f.name]))
    }
    loadError.value = ''
    labelsAufloesen()
  } catch (e) { loadError.value = e.message }
}

// Sichtbar: Kategorie (Reiter), Suche, alphabetisch; in „Alle“ wahlweise nach Kategorie gruppiert.
const suchAktiv = computed(() => !!suche.value.trim())
const nachKategorieAktiv = computed(() => wahl.value === ALLE && nachKategorie.value)
const gefiltert = computed(() => {
  const s = suche.value.trim().toLowerCase()
  const basis = !s ? liste.value
    : liste.value.filter((e) => [e.wort, e.transliteration, e.erklaerung].some((t) => (t || '').toLowerCase().includes(s)))
  return lexikonListe(basis, { wahl: wahl.value, kategorien: kategorien.value, nachKategorie: nachKategorieAktiv.value })
})

// Gruppen (app-kern ListenAnsicht `gruppe`): nach Kategorie oder je Anfangsbuchstabe; beim Suchen ohne Buchstaben.
const KOPFLEISTE = 56
const kopfHoehe = ref(0)
const stickyOben = computed(() => `${KOPFLEISTE + kopfHoehe.value}px`)
const kategorieGruppe = computed(() => gruppenSchluessel(kategorien.value))
const eintragGruppe = computed(() => {
  if (nachKategorieAktiv.value) return kategorieGruppe.value
  return suchAktiv.value ? null : (e) => buchstabeVon(e.wort)
})
const gruppenZahl = computed(() => {
  const z = {}
  for (const e of gefiltert.value) { const k = kategorieGruppe.value(e); z[k] = (z[k] || 0) + 1 }
  return z
})
const gruppenTitel = (k) => (nachKategorieAktiv.value ? `${titel(k)} · ${gruppenZahl.value[k] || 0}` : k)

// A–Z-Leiste: springt zum Buchstaben; nach Kategorie gruppiert innerhalb der Kategorie, die gerade oben steht.
const gruppeRefs = new Map()
const merkeGruppe = (el, k) => (el ? gruppeRefs.set(k, el) : gruppeRefs.delete(k))
const eintragRefs = new Map()
const markiertId = ref('')
let markTimer = 0
const sprungAktiv = computed(() => gefiltert.value.length > 0 && !loadError.value && !suchAktiv.value)
const sprungListe = ref(null)   // Einträge der Kategorie oben (nur bei Gruppen nach Kategorie)
function obereKategorie() {
  // Gruppen in Reihenfolge der Liste; die letzte, deren Überschrift schon oben angekommen ist, ist die aktuelle.
  const grenze = KOPFLEISTE + kopfHoehe.value + 8
  const reihe = [...new Set(gefiltert.value.map(kategorieGruppe.value))]
  let oben = reihe[0]
  for (const k of reihe) if ((gruppeRefs.get(k)?.getBoundingClientRect().top ?? Infinity) <= grenze) oben = k
  return oben
}
const vorhandeneBuchstaben = computed(() => new Set((sprungListe.value || gefiltert.value).map((e) => buchstabeVon(e.wort))))
function zuBuchstabe(b, sanft) {
  const basis = nachKategorieAktiv.value ? gefiltert.value.filter((e) => kategorieGruppe.value(e) === obereKategorie()) : gefiltert.value
  const i = indexFuerBuchstabe(basis.map((e) => e.wort), b)
  const e = basis[i]
  if (!e) return
  const ueberschrift = !nachKategorieAktiv.value && gruppeRefs.get(buchstabeVon(e.wort))
  const el = ueberschrift || eintragRefs.get(e.id)
  el?.scrollIntoView({ block: 'start', behavior: sanft ? 'smooth' : 'auto' })
  if (!ueberschrift) {
    markiertId.value = e.id
    clearTimeout(markTimer)
    markTimer = setTimeout(() => { markiertId.value = '' }, 1200)
  }
}
// Bei Gruppen nach Kategorie zeigt die Leiste die Buchstaben der Kategorie, die oben steht.
function sprungListeAktualisieren() {
  sprungListe.value = nachKategorieAktiv.value
    ? gefiltert.value.filter((e) => kategorieGruppe.value(e) === obereKategorie()) : null
}
let scrollPlan = 0
function beimScrollen() { cancelAnimationFrame(scrollPlan); scrollPlan = requestAnimationFrame(sprungListeAktualisieren) }
watch([gefiltert, nachKategorieAktiv], () => nextTick(sprungListeAktualisieren))
onMounted(() => window.addEventListener('scroll', beimScrollen, { passive: true }))
onBeforeUnmount(() => { window.removeEventListener('scroll', beimScrollen); clearTimeout(markTimer) })

// Export (app-kern): genau das Sichtbare, in „Alle“ wahlweise nach Kategorie gruppiert.
const exportDaten = computed(() => ({
  app: 'Bibelschule',
  liste: ['Lexikon', wahl.value !== ALLE ? titel(wahl.value) : ''],
  titel: wahl.value !== ALLE ? `Lexikon – ${titel(wahl.value)}` : 'Lexikon',
  untertitel: suchAktiv.value ? `Suche „${suche.value.trim()}“` : '',
  merkSchluessel: 'bibelschule.lexikon',
  einheit: ['Eintrag', 'Einträge'],
  zeilen: gefiltert.value,
  spalten: [
    { key: 'wort', titel: 'Begriff', wert: (e) => e.wort },
    { key: 'kategorie', titel: 'Kategorie', option: 'Kategorie', optional: true, wert: (e) => einzahl(kategorieGruppe.value(e)) },
    { key: 'transliteration', titel: 'Transliteration', option: 'Transliteration', optional: true, standard: false, wert: (e) => e.transliteration },
    { key: 'erklaerung', titel: 'Erklärung', option: 'Erklärung', optional: true, standard: false, wert: (e) => e.erklaerung },
    { key: 'stellen', titel: 'Bibelstellen', option: 'Bibelstellen', optional: true, wert: (e) => (e.stellen || []).map(stelleAnzeige) },
  ],
  gruppen: wahl.value === ALLE ? { option: 'Nach Kategorie gruppieren', titel: (e) => titel(kategorieGruppe.value(e)),
    rang: rangFunktion(kategorien.value), standard: true } : null,
}))

// Am Handy: Neu und Export nur als Symbol, damit Suche, Neu und Export in eine Zeile passen.
const schmal = ref(false)
const schmalPruefen = () => { schmal.value = window.innerWidth < 640 }
onMounted(() => { schmalPruefen(); window.addEventListener('resize', schmalPruefen) })
onBeforeUnmount(() => window.removeEventListener('resize', schmalPruefen))

const formular = ref(null)
function neuOeffnen() {
  form.value = blank()
  anlegen.value = true
  nextTick(() => formular.value?.scrollIntoView({ block: 'center', behavior: 'smooth' }))
}

function stellenListe(text) {
  return (text || '').split(/[;\n]/).map((s) => s.trim()).filter(Boolean)
}

async function add() {
  error.value = ''
  try {
    const kategorie = await formKategorie(form.value)
    await glossar.add({ wort: form.value.wort, transliteration: form.value.transliteration,
      erklaerung: form.value.erklaerung, stellen: stellenListe(form.value.stellenText), kategorie })
    if (wahl.value !== ALLE && wahl.value !== kategorie) wahl.value = kategorie   // neuer Eintrag bleibt sichtbar
    const wort = form.value.wort.trim()
    anlegen.value = false
    form.value = blank()
    await load()
    suchBeiId.value = liste.value.filter((x) => x.wort === wort).pop()?.id || null
  } catch (e) { error.value = e.message }
}

async function remove(e) {
  if (!confirm(`„${e.wort}“ aus dem Lexikon löschen?`)) return
  await glossar.remove(e.id)
  await load()
}

function openEdit(e) {
  editError.value = ''
  editForm.value = { wort: e.wort, transliteration: e.transliteration || '', erklaerung: e.erklaerung || '',
    stellenText: (e.stellen || []).map(stelleAnzeige).join('; '), kategorie: kategorieGruppe.value(e), neueKategorie: '' }
  bearbeitetId.value = e.id
}

async function saveEdit() {
  editError.value = ''
  speichert.value = true
  try {
    const kategorie = await formKategorie(editForm.value)
    await glossar.update(bearbeitetId.value, { wort: editForm.value.wort, transliteration: editForm.value.transliteration,
      erklaerung: editForm.value.erklaerung, stellen: stellenListe(editForm.value.stellenText), kategorie })
    bearbeitetId.value = null
    await load()
  } catch (e) { editError.value = e.message }
  finally { speichert.value = false }
}

// Kanonische Adresse ("Joh.3.16") -> lesbare, kurze Schreibweise ("Joh 3,16") fürs Chip und für /api/bibel/stelle
// (das freien Text wie "Joh 3,16" erwartet, nicht die kanonische Punkt-Schreibweise).
function stelleAnzeige(stelle) {
  const teile = stelle.split('.')
  return teile.length >= 3 ? `${teile[0]} ${teile[1]},${teile[2]}` : stelle
}

// Tippen auf eine Bibelstelle öffnet den gemeinsamen Bibel-Leser (Schnittstelle useBibeltext), nicht das PDF.
const { oeffneBibelstelle } = useBibeltext()
function inBibelOeffnen(stelle) { oeffneBibelstelle(stelleAnzeige(stelle)) }

// „Stellen suchen“: je Eintrag aufklappbar, auch gleich nach dem Anlegen. Übernommene Treffer kommen als
// Bibelstellen in den Eintrag (gleicher Weg wie Bearbeiten -> Speichern).
const suchBeiId = ref(null)
const uebernimmt = ref(false)
const uebernahmeFehler = ref('')
async function stellenUebernehmen(e, neu) {
  uebernahmeFehler.value = ''
  uebernimmt.value = true
  try {
    await glossar.update(e.id, { wort: e.wort, transliteration: e.transliteration || '', erklaerung: e.erklaerung || '',
      stellen: [...(e.stellen || []).map(stelleAnzeige), ...neu] })
    await load()
  } catch (err) { uebernahmeFehler.value = err.message }
  finally { uebernimmt.value = false }
}

onMounted(() => { kategorienLaden(); load() })
</script>

<template>
  <h1 class="text-3xl font-semibold tracking-tight">Lexikon</h1>
  <p class="mt-1 text-slate-500 dark:text-slate-400">
    Personen, Orte und Begriffe mit Erklärung, Bibelstellen und Verknüpfung zu Register-Einträgen eines Fachs.
  </p>

  <!-- Fester Kopf: Reiter je Kategorie (mit Anzahl, je Gerät gemerkt), Suche, Gruppieren, Neu und Export.
       Am Handy klappt er beim Scrollen auf eine Zeile zusammen (Kategorie als Auswahl). -->
  <ListenKopf v-slot="{ kompakt }" v-model:hoehe="kopfHoehe" :oben="KOPFLEISTE" class="-mx-4 mt-4 px-4 py-2">
    <div v-if="!kompakt" class="flex flex-wrap items-center gap-1.5" role="tablist" aria-label="Kategorie">
      <button type="button" role="tab" :aria-selected="wahl === 'alle'" class="chip" :class="wahl === 'alle' ? 'chip-an' : ''"
        @click="wahl = 'alle'">Alle <span class="chip-zahl">{{ zahlen.alle }}</span></button>
      <button v-for="k in kategorien" :key="k.schluessel" type="button" role="tab" :aria-selected="wahl === k.schluessel"
        class="chip" :class="wahl === k.schluessel ? 'chip-an' : ''" @click="wahl = k.schluessel">
        {{ k.mehrzahl }} <span class="chip-zahl">{{ zahlen[k.schluessel] || 0 }}</span>
      </button>
      <form v-if="neueKategorieOffen" class="flex items-center gap-1" @submit.prevent="neueKategorieSpeichern">
        <input ref="neueKategorieFeld" v-model="neueKategorieName" class="input !w-36 !py-1 text-sm" placeholder="z. B. Völker"
          aria-label="Name der neuen Kategorie" enterkeyhint="done" @keydown.esc="neueKategorieOffen = false" />
        <button class="btn btn-primary !px-2.5 !py-1 text-sm">Anlegen</button>
      </form>
      <button v-else type="button" class="chip" title="Eigene Kategorie anlegen" aria-label="Eigene Kategorie anlegen"
        @click="neueKategorieOeffnen">+</button>
      <button v-if="wahl === 'alle'" type="button" class="chip ml-auto" :aria-pressed="nachKategorie"
        title="In „Alle“ nach Kategorie gruppieren" @click="nachKategorie = !nachKategorie">
        <span class="grid h-4 w-4 place-items-center rounded border text-[10px] leading-none"
          :class="nachKategorie ? 'border-primary bg-primary text-white' : 'border-slate-400'">{{ nachKategorie ? '✓' : '' }}</span>
        nach Kategorie
      </button>
    </div>

    <ListenWerkzeug :umschalter="false" :exportieren="liste.length ? exportDaten : null" :kompakt="kompakt || schmal" :class="kompakt ? '' : 'mt-2'">
      <select v-if="kompakt" v-model="wahl" class="input min-w-0 flex-1 !py-2 !pl-2.5 text-sm" aria-label="Kategorie">
        <option value="alle">Alle ({{ zahlen.alle }})</option>
        <option v-for="k in kategorien" :key="k.schluessel" :value="k.schluessel">{{ k.mehrzahl }} ({{ zahlen[k.schluessel] || 0 }})</option>
      </select>
      <input v-model="suche" class="input min-w-0" :class="kompakt ? 'flex-1 !py-2 text-sm' : 'flex-[1_1_10rem] !py-2'" placeholder="Suchen …"
        aria-label="Lexikon durchsuchen" enterkeyhint="search" @keydown.esc="suche = ''" />
      <button v-if="!anlegen" type="button" class="btn btn-outline shrink-0 !py-2" :class="kompakt || schmal ? '!px-3' : ''" title="Neuer Eintrag"
        @click="neuOeffnen"><AppIcon name="plus" class="h-4 w-4" /><span :class="kompakt || schmal ? 'sr-only' : ''">Neu</span></button>
    </ListenWerkzeug>
    <p v-if="!kompakt && aktuelleKategorie?.eigen" class="mt-1 text-xs">
      <button type="button" class="text-rose-600 hover:underline dark:text-rose-400" @click="kategorieLoeschen(aktuelleKategorie)">
        Kategorie „{{ aktuelleKategorie.name }}“ löschen</button>
    </p>
    <p v-if="kategorieFehler" class="mt-1 text-sm text-rose-600 dark:text-rose-400">{{ kategorieFehler }}</p>
  </ListenKopf>

  <form v-if="anlegen" ref="formular" class="panel mt-3 grid gap-3 p-4" @submit.prevent="add">
    <div class="grid gap-3 sm:grid-cols-2">
      <input v-model="form.wort" class="input" placeholder="Begriff, z. B. ἀγάπη oder Areopag" aria-label="Begriff" />
      <input v-model="form.transliteration" class="input" placeholder="Transliteration, z. B. agapē" aria-label="Transliteration" />
    </div>
    <div class="flex flex-wrap gap-2">
      <select v-model="form.kategorie" class="input min-w-0 flex-[1_1_10rem]" aria-label="Kategorie">
        <option v-for="k in kategorien" :key="k.schluessel" :value="k.schluessel">{{ k.name }}</option>
        <option :value="NEU">Neue Kategorie …</option>
      </select>
      <input v-if="form.kategorie === NEU" v-model="form.neueKategorie" class="input min-w-0 flex-[1_1_10rem]"
        placeholder="Name, z. B. Volk" aria-label="Name der neuen Kategorie" />
    </div>
    <textarea v-model="form.erklaerung" class="input" rows="3" placeholder="Erklärung" aria-label="Erklärung" />
    <input v-model="form.stellenText" class="input" placeholder="Bibelstellen, z. B. Joh 3,16; 1Kor 13,4" aria-label="Bibelstellen" />
    <p class="text-xs text-slate-500 dark:text-slate-400">Mehrere Stellen mit Semikolon trennen, jede braucht einen Vers (z. B. „Joh 3,16“, nicht „Joh 3“).</p>
    <div class="flex flex-wrap items-center gap-2">
      <button class="btn btn-primary">Eintrag anlegen</button>
      <button type="button" class="btn btn-ghost" @click="anlegen = false; form = blank()">Abbrechen</button>
      <span v-if="error" class="text-sm text-rose-600 dark:text-rose-400">{{ error }}</span>
    </div>
  </form>

  <p v-if="loadError" class="mt-6 text-sm text-rose-600 dark:text-rose-400">{{ loadError }}</p>

  <ListenAnsicht v-if="!loadError && gefiltert.length" class="mt-3" :eintraege="gefiltert" ansicht="liste"
    :gruppe="eintragGruppe" :gruppen-titel="gruppenTitel" :gruppe-ref="merkeGruppe" :sticky-oben="stickyOben"
    liste-klasse="grid grid-cols-1 items-start gap-3 sm:grid-cols-2"
    :eintrag-ref="(el, e) => (el ? eintragRefs.set(e.id, el) : eintragRefs.delete(e.id))"
    :eintrag-klasse="(e) => ['panel min-w-0 p-4 transition-shadow', markiertId === e.id ? 'ring-2 ring-primary' : '']">
    <template #eintrag="{ eintrag: e }">
      <div v-if="bearbeitetId !== e.id">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0">
            <div class="flex items-center gap-1.5">
              <p class="truncate text-lg font-semibold">{{ e.wort }}</p>
              <button class="btn btn-ghost !p-1.5 shrink-0" :aria-label="`${e.wort} bearbeiten`" @click="openEdit(e)">
                <AppIcon name="stift" class="h-3.5 w-3.5" />
              </button>
            </div>
            <p v-if="e.transliteration" class="text-sm italic text-slate-500 dark:text-slate-400">{{ e.transliteration }}</p>
          </div>
          <button class="btn btn-danger !px-2.5 !py-1 shrink-0" :aria-label="`${e.wort} löschen`" @click="remove(e)">Löschen</button>
        </div>
        <!-- Kategorie mit einem Klick umstellen (native Auswahl, am iPhone das Rad) -->
        <label class="kategorie-wahl mt-1.5" :class="kategorieSpeichertId === e.id ? 'opacity-50' : ''">
          <span class="sr-only">Kategorie von {{ e.wort }}</span>
          <select :value="kategorieGruppe(e)" :disabled="kategorieSpeichertId === e.id" @change="kategorieUmstellen(e, $event.target.value)">
            <option v-for="k in kategorien" :key="k.schluessel" :value="k.schluessel">{{ k.name }}</option>
            <option :value="NEU">Neue Kategorie …</option>
          </select>
        </label>
        <p v-if="e.erklaerung" class="mt-2 whitespace-pre-line break-words text-sm">{{ e.erklaerung }}</p>
        <div v-if="e.stellen?.length" class="mt-3 flex flex-wrap gap-1.5">
          <button v-for="st in e.stellen" :key="st" type="button" :title="`${stelleAnzeige(st)} – in der Bibel öffnen`"
            class="rounded-full bg-backdrop px-2.5 py-1 text-xs font-medium text-theme-inv opacity-80 transition hover:opacity-100"
            @click="inBibelOeffnen(st)">{{ stelleAnzeige(st) }}</button>
        </div>

        <div v-if="e.register_verweise?.length" class="mt-2 flex flex-wrap gap-1.5">
          <span v-for="v in e.register_verweise" :key="v.id"
            class="inline-flex max-w-full items-center gap-1 rounded-full bg-highlight px-2.5 py-1 text-xs font-medium text-theme-inv">
            <span class="min-w-0 break-words">{{ verweisLabels[v.id] || 'lädt …' }}</span>
            <button type="button" class="shrink-0 opacity-60 hover:opacity-100" :aria-label="'Verknüpfung entfernen'"
              @click="verweisEntfernen(e.id, v.id)">
              <AppIcon name="x" class="h-3 w-3" />
            </button>
          </span>
        </div>

        <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1">
          <button v-if="suchBeiId !== e.id" type="button" class="inline-flex items-center gap-1 text-xs text-primary hover:underline"
            @click="suchBeiId = e.id">Stellen suchen</button>
          <button v-if="verknuepfenBeiId !== e.id" type="button" class="text-xs text-primary hover:underline"
            @click="verknuepfenOeffnen(e.id)">+ mit Register-Eintrag verknüpfen</button>
        </div>
        <StellenSuche v-if="suchBeiId === e.id" :eintrag="e" :speichert="uebernimmt"
          @uebernehmen="(neu) => stellenUebernehmen(e, neu)" @schliessen="suchBeiId = null" />
        <p v-if="suchBeiId === e.id && uebernahmeFehler" class="mt-1 text-xs text-rose-600 dark:text-rose-400">{{ uebernahmeFehler }}</p>

        <div v-if="verknuepfenBeiId === e.id" class="mt-2 grid gap-2 rounded-lg bg-backdrop p-3">
          <select v-model="verknuepfenFach" class="input !py-1.5 text-sm" @change="verknuepfenFachGewaehlt">
            <option value="" disabled>Fach wählen …</option>
            <option v-for="(name, id) in subjectNamen" :key="id" :value="id">{{ name }}</option>
          </select>
          <select v-if="verknuepfenFach" v-model="verknuepfenRegister" class="input !py-1.5 text-sm" @change="verknuepfenRegisterGewaehlt">
            <option value="" disabled>Register wählen …</option>
            <option v-for="r in verknuepfenRegisterListe" :key="r.id" :value="r.id">{{ r.name }}</option>
          </select>
          <select v-if="verknuepfenRegister" v-model="verknuepfenEintrag" class="input !py-1.5 text-sm">
            <option value="" disabled>Eintrag wählen …</option>
            <option v-for="re in verknuepfenEintragListe" :key="re.id" :value="re.id">{{ re.name }}</option>
          </select>
          <div class="flex gap-2">
            <button type="button" class="btn btn-primary !py-1 !text-sm" :disabled="!verknuepfenEintrag" @click="verknuepfenSpeichern">Verknüpfen</button>
            <button type="button" class="btn btn-ghost !py-1 !text-sm" @click="verknuepfenBeiId = null">Abbrechen</button>
          </div>
          <p v-if="verknuepfenFehler" class="text-xs text-rose-600 dark:text-rose-400">{{ verknuepfenFehler }}</p>
        </div>
      </div>

      <form v-else class="grid gap-2" @submit.prevent="saveEdit">
        <input v-model="editForm.wort" class="input" placeholder="Begriff" aria-label="Begriff" />
        <input v-model="editForm.transliteration" class="input" placeholder="Transliteration" aria-label="Transliteration" />
        <select v-model="editForm.kategorie" class="input" aria-label="Kategorie">
          <option v-for="k in kategorien" :key="k.schluessel" :value="k.schluessel">{{ k.name }}</option>
          <option :value="NEU">Neue Kategorie …</option>
        </select>
        <input v-if="editForm.kategorie === NEU" v-model="editForm.neueKategorie" class="input" placeholder="Name, z. B. Volk"
          aria-label="Name der neuen Kategorie" />
        <textarea v-model="editForm.erklaerung" class="input" rows="3" placeholder="Erklärung" aria-label="Erklärung" />
        <input v-model="editForm.stellenText" class="input" placeholder="Bibelstellen, z. B. Joh 3,16; 1Kor 13,4" aria-label="Bibelstellen" />
        <div class="flex gap-2">
          <button class="btn btn-primary !py-1.5" :disabled="speichert">{{ speichert ? 'Speichert …' : 'Speichern' }}</button>
          <button type="button" class="btn btn-ghost !py-1.5" @click="bearbeitetId = null">Abbrechen</button>
        </div>
        <p v-if="editError" class="text-sm text-rose-600 dark:text-rose-400">{{ editError }}</p>
      </form>
    </template>
  </ListenAnsicht>

  <EmptyState v-if="!loadError && !liste.length && !anlegen" title="Noch kein Eintrag" text="Lege den ersten Begriff an.">
    <button class="btn btn-primary" @click="neuOeffnen">Ersten Eintrag anlegen</button>
  </EmptyState>
  <p v-else-if="!loadError && !gefiltert.length && liste.length" class="mt-6 text-sm text-slate-500 dark:text-slate-400">
    <template v-if="suchAktiv">Kein Eintrag passt zur Suche.</template>
    <template v-else>In „{{ titel(wahl) }}“ gibt es noch keinen Eintrag. Mit der Auswahl an einem Eintrag lässt er sich hierher umstellen.</template>
  </p>

  <AlphabetLeiste v-if="sprungAktiv" :vorhanden="vorhandeneBuchstaben" @springen="zuBuchstabe" />
</template>

<style scoped>
.chip { display: inline-flex; align-items: center; gap: 0.35rem; min-height: 34px; border-radius: 9999px; padding: 0.2rem 0.7rem;
  font-size: 0.875rem; border: 1px solid var(--color-highlight, rgb(148 163 184 / 0.4)); background: var(--color-theme, transparent); }
.chip:hover { opacity: 0.9; }
.chip-an { background: var(--color-primary, #0d9488); border-color: var(--color-primary, #0d9488); color: #fff; }
.chip-zahl { font-size: 0.75rem; opacity: 0.75; font-variant-numeric: tabular-nums; }
.kategorie-wahl { display: inline-flex; position: relative; }
.kategorie-wahl select { appearance: none; -webkit-appearance: none; border-radius: 9999px; padding: 0.2rem 1.5rem 0.2rem 0.65rem;
  font-size: 0.75rem; font-weight: 500; background: var(--color-backdrop, rgb(148 163 184 / 0.15)); color: inherit; cursor: pointer;
  border: 1px solid transparent; min-height: 28px; }
.kategorie-wahl::after { content: '▾'; position: absolute; right: 0.55rem; top: 50%; transform: translateY(-50%); font-size: 0.65rem;
  opacity: 0.6; pointer-events: none; }
</style>
