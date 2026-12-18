<script setup>
import { computed, inject, onMounted, ref } from 'vue'
import AppIcon from '../components/ui/AppIcon.vue'
import EmptyState from '../components/ui/EmptyState.vue'
import { useBibeltext } from '../composables/useBibeltext'

// Bibeltext lesen/suchen nur über die Schnittstelle useBibeltext; `bibel` bleibt für die Verwaltung der
// hinterlegten Datei (Index, Hochladen).
const bibel = inject('bibel')
const bibeltext = useBibeltext()
const kommentare = inject('kommentare')
const index = ref(null)
const loadError = ref('')
const laedtHoch = ref(false)
const hochladenFehler = ref('')
const dateiInput = ref(null)

// Lesen: Kapitel direkt als Text auf der Seite (keine PDF) – entweder über Bibelstelle (nachschlagen,
// markiert einen Vers) oder über Buch/Kapitel-Auswahl zum Durchlesen.
const sucheText = ref('')
const sucheFehler = ref('')
const kapitelLaedt = ref(false)
const gelesenesKapitel = ref(null)
const gewaehltesBuch = ref('')
const gewaehlteKapitelnummer = ref(1)
// Regal + Kapitel-Leiste stehen beim ersten Öffnen offen; sobald ein Text dasteht, klappen sie hinter einem
// Knopf ein (sonst scrollt man bei jedem Kapitel erst am ganzen Regal vorbei) – Klick auf den Knopf öffnet sie wieder.
const auswahlOffen = ref(true)

// Konkordanz/Stichwortsuche (Arbeitspaket B): durchsucht den Verstext aller Bücher, Treffer springen ins
// gelesene Kapitel (gleiche Anzeige wie oben, nur mit dem Treffer-Vers markiert statt einer nachgeschlagenen Stelle).
const sucheWort = ref('')
const sucheTreffer = ref(null)
const sucheLaedt = ref(false)
const sucheFehler2 = ref('')

// Kommentare zum angeklickten Vers (ein Klick auf eine Versnummer wählt sie aus, siehe versWaehlen).
const ausgewaehlterVers = ref(null)
const kommentarEintraege = ref([])
const kommentareFehler = ref('')
const kommentareLaedt = ref(false)

async function load() {
  try { index.value = await bibel.index(); loadError.value = '' }
  catch (e) { loadError.value = e.message }
}

async function nachschlagen() {
  if (!sucheText.value.trim()) return
  sucheFehler.value = ''
  kapitelLaedt.value = true
  try {
    const ergebnis = await bibeltext.nachschlagen(sucheText.value)
    gelesenesKapitel.value = ergebnis
    gewaehltesBuch.value = ergebnis.buch
    gewaehlteKapitelnummer.value = ergebnis.kapitel
    auswahlOffen.value = false
    if (ergebnis.markiert) await versWaehlen(ergebnis.markiert)
    else { ausgewaehlterVers.value = null; kommentarEintraege.value = [] }
  } catch (e) { sucheFehler.value = e.message; gelesenesKapitel.value = null }
  finally { kapitelLaedt.value = false }
}

async function kapitelLesen(buch, nummer, markierterVers = null) {
  sucheFehler.value = ''
  kapitelLaedt.value = true
  try {
    const ergebnis = await bibeltext.kapitel(buch, nummer)
    ergebnis.markiert = markierterVers
    gelesenesKapitel.value = ergebnis
    gewaehltesBuch.value = buch
    gewaehlteKapitelnummer.value = nummer
    auswahlOffen.value = false
    if (markierterVers) await versWaehlen(markierterVers)
    else { ausgewaehlterVers.value = null; kommentarEintraege.value = [] }
  } catch (e) { sucheFehler.value = e.message }
  finally { kapitelLaedt.value = false }
}

async function versWaehlen(vers) {
  ausgewaehlterVers.value = vers
  kommentareFehler.value = ''
  kommentareLaedt.value = true
  try { kommentarEintraege.value = await kommentare.zuStelle(gewaehltesBuch.value, gewaehlteKapitelnummer.value, vers) }
  catch (e) { kommentareFehler.value = e.message; kommentarEintraege.value = [] }
  finally { kommentareLaedt.value = false }
}

async function suchen() {
  if (!sucheWort.value.trim()) return
  sucheFehler2.value = ''
  sucheLaedt.value = true
  trefferBuch.value = ''
  trefferSichtbar.value = SCHRITT
  try { sucheTreffer.value = await bibeltext.suche(sucheWort.value) }
  catch (e) { sucheFehler2.value = e.message; sucheTreffer.value = null }
  finally { sucheLaedt.value = false }
}

function trefferSpringen(t) {
  kapitelLesen(t.buch, t.kapitel, t.vers)
}

// Konkordanz über die ganze Bibel (seit 2026-11-16 ohne 200er-Grenze): Treffer nach Buch gruppiert, oben eine
// Zusammenfassung mit Buch-Chips zum Filtern; lange Listen erscheinen schrittweise („Mehr anzeigen“).
const SCHRITT = 100
const trefferBuch = ref('')          // '' = alle Bücher
const trefferSichtbar = ref(SCHRITT)
const trefferJeBuch = computed(() => {
  const gruppen = []
  for (const t of sucheTreffer.value || []) {
    const letzte = gruppen[gruppen.length - 1]
    if (letzte && letzte.buch === t.buch) letzte.anzahl++
    else gruppen.push({ buch: t.buch, name: t.name, anzahl: 1 })
  }
  return gruppen
})
const trefferGefiltert = computed(() => (sucheTreffer.value || []).filter((t) => !trefferBuch.value || t.buch === trefferBuch.value))
const trefferGezeigt = computed(() => trefferGefiltert.value.slice(0, trefferSichtbar.value))
function trefferFilter(buch) { trefferBuch.value = trefferBuch.value === buch ? '' : buch; trefferSichtbar.value = SCHRITT }

// Bücherregal: je Buch ein Rücken, dicker je mehr Kapitel das Buch hat (drei Stufen). Ein Klick wählt das Buch
// (ohne schon ein Kapitel zu laden), dann das Kapitel aus der Nummernleiste, erst dann steht der Text da.
const TESTAMENT_GRENZE = 39   // die ersten 39 Bücher (Index 0-38) sind das Alte Testament
const regale = computed(() => !index.value ? [] : [
  { titel: 'Altes Testament', buecher: index.value.buecher.filter((b) => b.index < TESTAMENT_GRENZE), farbe: 'bg-teal-800' },
  { titel: 'Neues Testament', buecher: index.value.buecher.filter((b) => b.index >= TESTAMENT_GRENZE), farbe: 'bg-teal-600' },
])
const RUECKEN = { 1: 'w-4 h-32', 2: 'w-5 h-36', 3: 'w-7 h-40' }
function dicke(b) { return b.kapitel_gesamt <= 8 ? 1 : b.kapitel_gesamt <= 29 ? 2 : 3 }
const gewaehltesBuchInfo = computed(() => index.value?.buecher.find((b) => b.short === gewaehltesBuch.value) || null)
function buchWaehlen(b) {
  gewaehltesBuch.value = b.short
  gelesenesKapitel.value = null
  sucheFehler.value = ''
}
// Seit 2026-11-16 (Wunsch Nutzer): nach der Buchwahl verschwindet das Regal, es bleibt nur die Kapitel-Leiste
// mit „Anderes Buch“, das das Regal wieder zeigt.
function anderesBuch() {
  gewaehltesBuch.value = ''
  gelesenesKapitel.value = null
  auswahlOffen.value = true
}

function vor() {
  if (gelesenesKapitel.value && gelesenesKapitel.value.kapitel < gelesenesKapitel.value.kapitel_gesamt) {
    kapitelLesen(gewaehltesBuch.value, gelesenesKapitel.value.kapitel + 1)
  }
}
function zurueck() {
  if (gelesenesKapitel.value && gelesenesKapitel.value.kapitel > 1) {
    kapitelLesen(gewaehltesBuch.value, gelesenesKapitel.value.kapitel - 1)
  }
}

async function dateiGewaehlt(e) {
  const datei = e.target.files[0]
  e.target.value = ''
  if (!datei) return
  hochladenFehler.value = ''
  laedtHoch.value = true
  try { index.value = await bibel.hochladen(datei) }
  catch (e) { hochladenFehler.value = e.message }
  finally { laedtHoch.value = false }
}

onMounted(load)
</script>

<template>
  <h1 class="text-3xl font-semibold tracking-tight">Bibel</h1>
  <p class="mt-1 text-slate-500 dark:text-slate-400">
    Eine Bibel als PDF, auf die Bibelstellen in der ganzen App verweisen können – ein Klick führt direkt zur
    passenden Seite. Kapitel 1 eines Buches liegt genau auf dessen Startseite, andere Kapitel sind nur ungefähr
    (gleichmäßig zwischen Buchanfang und -ende verteilt), siehe Projektnotizen.
  </p>

  <p v-if="loadError" class="mt-6 text-sm text-rose-600 dark:text-rose-400">{{ loadError }}</p>

  <div v-if="index" class="panel mt-6 p-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <p class="font-semibold">{{ index.dateiname || 'Noch keine Bibel hinterlegt' }}</p>
        <p v-if="index.dateiname" class="text-sm text-slate-500 dark:text-slate-400">
          <a :href="bibeltext.pdfUrl()" target="_blank" class="text-primary hover:underline">PDF öffnen</a>
        </p>
      </div>
      <label class="btn btn-outline inline-flex cursor-pointer">
        {{ laedtHoch ? 'Lädt hoch …' : (index.dateiname ? 'Neu hochladen' : 'PDF hochladen') }}
        <input ref="dateiInput" type="file" accept="application/pdf" class="hidden" :disabled="laedtHoch" @change="dateiGewaehlt" />
      </label>
    </div>
    <p v-if="laedtHoch" class="mt-2 text-sm text-slate-500 dark:text-slate-400">
      Seiten werden gerade erkannt (wenige Sekunden) …
    </p>
    <p v-else-if="index.dateiname && !index.hat_verse" class="mt-2 text-sm text-amber-700 dark:text-amber-300">
      Die Verse werden im Hintergrund eingelesen – das dauert bei einer ganzen Bibel 1–2 Minuten. Diese Seite
      später neu laden, um den Stand zu sehen.
    </p>
    <p v-if="hochladenFehler" class="mt-2 text-sm text-rose-600 dark:text-rose-400">{{ hochladenFehler }}</p>
  </div>

  <EmptyState v-else-if="!loadError" title="Lädt …" text="" />

  <template v-if="index && index.dateiname && index.hat_verse">
    <h2 class="mb-3 mt-8 text-lg font-semibold">Lesen</h2>
    <div class="panel p-5">
      <form class="flex flex-wrap items-end gap-3" @submit.prevent="nachschlagen">
        <div class="min-w-48 flex-1">
          <label class="mb-1 block text-sm text-slate-500 dark:text-slate-400">Bibelstelle</label>
          <input v-model="sucheText" type="text" class="input" placeholder="z. B. Joh 3,16" />
        </div>
        <button class="btn btn-primary" :disabled="kapitelLaedt">Nachschlagen</button>
      </form>
      <p v-if="sucheFehler" class="mt-3 text-sm text-rose-600 dark:text-rose-400">{{ sucheFehler }}</p>

      <button v-if="gelesenesKapitel && !auswahlOffen" type="button"
              class="btn btn-outline mt-6 inline-flex items-center gap-2" @click="auswahlOffen = true">
        <AppIcon name="brille" class="h-4 w-4" />
        {{ gelesenesKapitel.name }} {{ gelesenesKapitel.kapitel }}
        <AppIcon name="chevron" class="h-4 w-4 opacity-60" />
      </button>

      <template v-else>
        <div v-for="r in (gewaehltesBuchInfo ? [] : regale)" :key="r.titel" class="mt-6">
          <p class="mb-2 text-sm font-medium text-slate-500 dark:text-slate-400">{{ r.titel }}</p>
          <div class="flex items-end gap-0.5 overflow-x-auto border-b-8 border-amber-900/70 px-1 pt-3 dark:border-amber-800/70">
            <button v-for="b in r.buecher" :key="b.index" type="button" :title="`${b.name} – ${b.kapitel_gesamt} Kapitel`"
              :aria-label="`${b.name}, ${b.kapitel_gesamt} Kapitel`" :aria-pressed="gewaehltesBuch === b.short"
              class="flex shrink-0 items-start justify-center rounded-t-sm pt-2 text-[11px] font-medium text-white shadow-sm transition hover:-translate-y-1"
              :class="[RUECKEN[dicke(b)], r.farbe, gewaehltesBuch === b.short ? '-translate-y-2 ring-2 ring-amber-400' : '']"
              @click="buchWaehlen(b)">
              <span class="whitespace-nowrap [writing-mode:vertical-rl]">{{ b.name }}</span>
            </button>
          </div>
        </div>

        <div v-if="gewaehltesBuchInfo" class="mt-6">
          <div class="mb-2 flex flex-wrap items-center justify-between gap-2">
            <p class="text-sm font-medium">{{ gewaehltesBuchInfo.name }} – Kapitel wählen</p>
            <button type="button" class="btn btn-outline !py-1.5 text-sm" @click="anderesBuch">Anderes Buch</button>
          </div>
          <div class="flex flex-wrap gap-1.5">
            <button v-for="n in gewaehltesBuchInfo.kapitel_gesamt" :key="n" type="button"
              class="btn !h-9 !min-w-9 !px-2 !py-0 text-sm tabular-nums"
              :class="gelesenesKapitel && gelesenesKapitel.buch === gewaehltesBuch && gelesenesKapitel.kapitel === n ? 'btn-primary' : 'btn-outline'"
              :disabled="kapitelLaedt" @click="kapitelLesen(gewaehltesBuch, n)">{{ n }}</button>
          </div>
        </div>
      </template>

      <div v-if="gelesenesKapitel" class="mt-6">
        <div class="mb-4 flex items-center justify-between gap-3">
          <button class="btn btn-ghost !p-2" :disabled="gelesenesKapitel.kapitel <= 1" aria-label="Voriges Kapitel" @click="zurueck">
            <AppIcon name="zurueck" class="h-4 w-4" />
          </button>
          <h3 class="text-xl font-semibold">{{ gelesenesKapitel.name }} {{ gelesenesKapitel.kapitel }}</h3>
          <button class="btn btn-ghost !p-2" :disabled="gelesenesKapitel.kapitel >= gelesenesKapitel.kapitel_gesamt"
                  aria-label="Nächstes Kapitel" @click="vor">
            <AppIcon name="vor" class="h-4 w-4" />
          </button>
        </div>
        <p v-if="gelesenesKapitel.verse.length === 0" class="text-sm text-slate-500 dark:text-slate-400">
          Für dieses Kapitel ist noch kein Verstext eingelesen.
        </p>

        <div v-else class="grid gap-6" :class="ausgewaehlterVers ? 'lg:grid-cols-[1fr_380px]' : ''">
          <p class="font-serif text-lg leading-[2.1] text-slate-800 dark:text-slate-200">
            <template v-for="v in gelesenesKapitel.verse" :key="v.id">
              <span v-if="v.ueberschrift || v.parallelstellen?.length" class="mb-1 mt-4 block font-sans first:mt-0">
                <span v-if="v.ueberschrift" class="block text-sm font-semibold italic">{{ v.ueberschrift }}</span>
                <span v-if="v.parallelstellen?.length" class="block text-xs text-slate-500 dark:text-slate-400">
                  <template v-for="(p, i) in v.parallelstellen" :key="p">
                    <button type="button" class="underline decoration-dotted hover:text-primary" @click="bibeltext.oeffneBibelstelle(p)">{{ p }}</button><span v-if="i < v.parallelstellen.length - 1">; </span>
                  </template>
                </span>
              </span>
              <span :class="v.vers === gelesenesKapitel.markiert || v.vers === ausgewaehlterVers ? 'rounded bg-primary/15 px-1 py-0.5 ring-1 ring-primary/30' : ''">
                <sup class="mr-0.5 cursor-pointer font-sans text-xs font-semibold text-primary hover:underline"
                     :title="`Kommentare zu Vers ${v.vers}`" @click="versWaehlen(v.vers)">{{ v.vers }}</sup>{{ v.text }}{{ ' ' }}
              </span>
            </template>
          </p>

          <div v-if="ausgewaehlterVers" class="lg:sticky lg:top-6 lg:max-h-[calc(100vh-3rem)] lg:self-start lg:overflow-y-auto
                      lg:border-l lg:border-slate-200 lg:pl-6 lg:dark:border-slate-700
                      max-lg:mt-2 max-lg:border-t max-lg:border-slate-200 max-lg:pt-4 max-lg:dark:border-slate-700">
            <div class="mb-2 flex items-center justify-between gap-3">
              <h4 class="text-sm font-semibold">
                Kommentare zu {{ gelesenesKapitel.name }} {{ gewaehlteKapitelnummer }},{{ ausgewaehlterVers }}
              </h4>
              <button type="button" class="shrink-0 text-sm text-primary hover:underline" @click="ausgewaehlterVers = null">
                Weiterlesen
              </button>
            </div>
            <p v-if="kommentareLaedt" class="mt-2 text-sm text-slate-500 dark:text-slate-400">Lädt …</p>
            <p v-else-if="kommentareFehler" class="mt-2 text-sm text-rose-600 dark:text-rose-400">{{ kommentareFehler }}</p>
            <p v-else-if="!kommentarEintraege.length" class="mt-2 text-sm text-slate-500 dark:text-slate-400">
              Noch kein Kommentar zu diesem Vers hinterlegt.
            </p>
            <ul v-else class="mt-2 grid gap-2">
              <li v-for="e in kommentarEintraege" :key="e.id" class="rounded-lg bg-backdrop p-3 text-sm">
                <p class="font-medium text-primary">
                  {{ e.quelle_titel }}<span v-if="e.quelle_sprache && e.quelle_sprache !== 'de'" class="ml-1 opacity-70">({{ e.quelle_sprache }})</span>
                  <span class="font-normal opacity-70"> · {{ e.buch_name }} {{ e.kapitel }},{{ e.vers_von }}<span v-if="e.vers_bis !== e.vers_von">–{{ e.vers_bis }}</span></span>
                </p>
                <p class="mt-1 whitespace-pre-line">{{ e.text }}</p>
              </li>
            </ul>
            <button type="button" class="mt-4 text-sm text-primary hover:underline" @click="ausgewaehlterVers = null">
              Weiterlesen ↓
            </button>
          </div>
        </div>
      </div>
    </div>

    <h2 class="mb-3 mt-8 text-lg font-semibold">Konkordanz</h2>
    <div class="panel p-5">
      <form class="flex flex-wrap items-end gap-3" @submit.prevent="suchen">
        <div class="min-w-48 flex-1">
          <label class="mb-1 block text-sm text-slate-500 dark:text-slate-400">Stichwort</label>
          <input v-model="sucheWort" type="text" class="input" placeholder="z. B. Gnade" />
        </div>
        <button class="btn btn-primary" :disabled="sucheLaedt">{{ sucheLaedt ? 'Sucht …' : 'Suchen' }}</button>
      </form>
      <p v-if="sucheFehler2" class="mt-3 text-sm text-rose-600 dark:text-rose-400">{{ sucheFehler2 }}</p>

      <p v-if="sucheTreffer && sucheTreffer.length === 0" class="mt-4 text-sm text-slate-500 dark:text-slate-400">
        Keine Fundstelle für „{{ sucheWort }}“.
      </p>
      <template v-else-if="sucheTreffer">
        <p class="mt-4 text-sm text-slate-500 dark:text-slate-400">
          {{ sucheTreffer.length.toLocaleString('de-DE') }} Fundstellen in {{ trefferJeBuch.length }}
          {{ trefferJeBuch.length === 1 ? 'Buch' : 'Büchern' }} der ganzen Bibel. Buch antippen zum Filtern.
        </p>
        <div class="mt-2 flex flex-wrap gap-1.5">
          <button v-for="g in trefferJeBuch" :key="g.buch" type="button"
            class="rounded-full border px-2.5 py-0.5 text-xs transition"
            :class="trefferBuch === g.buch ? 'border-primary bg-primary text-white' : 'border-highlight hover:bg-backdrop'"
            @click="trefferFilter(g.buch)">{{ g.name }} <span class="opacity-70">{{ g.anzahl }}</span></button>
        </div>
      </template>
      <ul v-if="sucheTreffer && sucheTreffer.length" class="mt-4 space-y-2">
        <li v-for="t in trefferGezeigt" :key="t.stelle">
          <button type="button" class="w-full rounded-lg p-2 text-left hover:bg-slate-100 dark:hover:bg-slate-800"
                  @click="trefferSpringen(t)">
            <span class="font-medium text-primary">{{ t.name }} {{ t.kapitel }},{{ t.vers }}</span>
            <span class="ml-2 text-sm text-slate-600 dark:text-slate-300">{{ t.kontext }}</span>
          </button>
        </li>
      </ul>
      <button v-if="trefferGefiltert.length > trefferSichtbar" type="button" class="btn btn-outline mt-3"
              @click="trefferSichtbar += SCHRITT">
        Mehr anzeigen ({{ (trefferGefiltert.length - trefferSichtbar).toLocaleString('de-DE') }} weitere)
      </button>
    </div>
  </template>
</template>
