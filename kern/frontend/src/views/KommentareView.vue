<script setup>
import { computed, inject, onMounted, ref } from 'vue'
import AppIcon from '../components/ui/AppIcon.vue'
import EmptyState from '../components/ui/EmptyState.vue'
import MenuButton from '../components/ui/MenuButton.vue'

const kommentare = inject('kommentare')

const quellen = ref([])
const loadError = ref('')
const ausgewaehlteQuelle = ref(null)
const eintraege = ref([])
const eintraegeError = ref('')

// Menü wie beim Bibel-Dienst: Bücherregal + Kapitel-Leiste, aber nur die Bücher/Kapitel, zu denen es
// tatsächlich einen Kommentar-Eintrag gibt (eine Quelle wie Matthew Henry deckt nur einen Teil der Bibel ab).
// Zeigt die Einträge ALLER Quellen zusammen zu dem gewählten Kapitel, nicht nur der oben ausgewählten.
const verzeichnis = ref([])
const verzeichnisError = ref('')
const TESTAMENT_GRENZE = 39
const regale = computed(() => !verzeichnis.value.length ? [] : [
  { titel: 'Altes Testament', buecher: verzeichnis.value.filter((b) => b.buch_index < TESTAMENT_GRENZE) },
  { titel: 'Neues Testament', buecher: verzeichnis.value.filter((b) => b.buch_index >= TESTAMENT_GRENZE) },
].filter((r) => r.buecher.length))
const gewaehltesBuch = ref('')
const gewaehltesBuchInfo = computed(() => verzeichnis.value.find((b) => b.buch === gewaehltesBuch.value) || null)
function buchWaehlen(b) {
  gewaehltesBuch.value = b.buch
  gewaehltesKapitel.value = null
  kapitelEintraege.value = []
}
const gewaehltesKapitel = ref(null)
const kapitelEintraege = ref([])
const kapitelFehler = ref('')
const kapitelLaedt = ref(false)
const auswahlOffen = ref(true)
async function kapitelWaehlen(buch, nummer) {
  kapitelFehler.value = ''
  kapitelLaedt.value = true
  try { kapitelEintraege.value = await kommentare.zuKapitel(buch, nummer) }
  catch (e) { kapitelFehler.value = e.message; kapitelEintraege.value = [] }
  finally {
    gewaehltesBuch.value = buch
    gewaehltesKapitel.value = nummer
    auswahlOffen.value = false
    kapitelLaedt.value = false
  }
}
async function ladeVerzeichnis() {
  try { verzeichnis.value = await kommentare.inhaltsverzeichnis(); verzeichnisError.value = '' }
  catch (e) { verzeichnisError.value = e.message }
}

const blankQuelle = () => ({ titel: '', autor: '', sprache: 'de', lizenz: '', quell_url: '', namensnennung: '' })
const neueQuelle = ref(false)
const quelleForm = ref(blankQuelle())
const quelleError = ref('')

const blankEintrag = () => ({ buch: '', kapitel: '', vers_von: '', vers_bis: '', text: '' })
const neuerEintrag = ref(false)
const eintragForm = ref(blankEintrag())
const eintragError = ref('')

// Text einfügen: der Nutzer tippt oder fügt eigenen Kommentartext ein (z. B. aus einem Buch, das er
// besitzt) – die App erkennt nur die Struktur (Versnummern am Zeilenanfang) und schlägt daraus
// mehrere Einträge vor, die man vor dem Anlegen noch prüfen/anpassen kann.
const textForm = ref(false)
const textBuch = ref('')
const textKapitel = ref('')
const textRoh = ref('')
const textFehler = ref('')
const textLaedt = ref(false)
const vorschlaege = ref([])   // { vers_von, vers_bis, text, uebernehmen }

async function textVorschau() {
  textFehler.value = ''
  textLaedt.value = true
  try {
    const stuecke = await kommentare.eintraegeVorschau(textBuch.value, textRoh.value)
    vorschlaege.value = stuecke.map((s) => ({ ...s, uebernehmen: true }))
    if (!vorschlaege.value.length) textFehler.value = 'Keine Stücke erkannt.'
  } catch (e) { textFehler.value = e.message }
  finally { textLaedt.value = false }
}

async function vorschlaegeSpeichern() {
  textFehler.value = ''
  const gewaehlt = vorschlaege.value.filter((v) => v.uebernehmen)
  for (const v of gewaehlt) {
    try {
      await kommentare.eintragAnlegen({
        quelle_id: ausgewaehlteQuelle.value.id,
        buch: textBuch.value,
        kapitel: Number(textKapitel.value),
        vers_von: Number(v.vers_von),
        vers_bis: Number(v.vers_bis || v.vers_von),
        text: v.text,
      })
    } catch (e) { textFehler.value = e.message; return }
  }
  textForm.value = false
  textBuch.value = ''
  textKapitel.value = ''
  textRoh.value = ''
  vorschlaege.value = []
  await quelleWaehlen(ausgewaehlteQuelle.value)
}

// Matthew Henry (HelloAO-API): Import läuft im Hintergrund beim Dienst (202 sofort zurück), hier nur anstoßen
// und auf "läuft" setzen – die neuen Einträge erscheinen erst nach einem Neuladen der Quellenliste.
const mhLaeuft = ref(false)
const mhFehler = ref('')
const mhGestartet = ref(false)
async function matthewHenryImportieren() {
  mhFehler.value = ''
  mhGestartet.value = false
  mhLaeuft.value = true
  try { await kommentare.matthewHenryImportieren(); mhGestartet.value = true }
  catch (e) { mhFehler.value = e.message }
  finally { mhLaeuft.value = false }
}

async function ladeQuellen() {
  try { quellen.value = await kommentare.quellen(); loadError.value = '' }
  catch (e) { loadError.value = e.message }
}

async function quelleWaehlen(q) {
  ausgewaehlteQuelle.value = q
  eintraegeError.value = ''
  try { eintraege.value = await kommentare.eintraegeZuQuelle(q.id) }
  catch (e) { eintraegeError.value = e.message }
}

async function quelleAnlegen() {
  quelleError.value = ''
  try {
    const q = await kommentare.quelleAnlegen(quelleForm.value)
    neueQuelle.value = false
    quelleForm.value = blankQuelle()
    await ladeQuellen()
    await quelleWaehlen(q)
  } catch (e) { quelleError.value = e.message }
}

async function quelleLoeschen(q) {
  if (!confirm(`Quelle „${q.titel}" mit allen ihren Kommentar-Einträgen löschen?`)) return
  await kommentare.quelleLoeschen(q.id)
  if (ausgewaehlteQuelle.value?.id === q.id) { ausgewaehlteQuelle.value = null; eintraege.value = [] }
  await ladeQuellen()
}

async function eintragAnlegen() {
  eintragError.value = ''
  try {
    await kommentare.eintragAnlegen({
      quelle_id: ausgewaehlteQuelle.value.id,
      buch: eintragForm.value.buch,
      kapitel: Number(eintragForm.value.kapitel),
      vers_von: Number(eintragForm.value.vers_von),
      vers_bis: Number(eintragForm.value.vers_bis || eintragForm.value.vers_von),
      text: eintragForm.value.text,
    })
    neuerEintrag.value = false
    eintragForm.value = blankEintrag()
    await quelleWaehlen(ausgewaehlteQuelle.value)
  } catch (e) { eintragError.value = e.message }
}

async function eintragLoeschen(e) {
  if (!confirm('Diesen Kommentar-Eintrag löschen?')) return
  await kommentare.eintragLoeschen(e.id)
  await quelleWaehlen(ausgewaehlteQuelle.value)
}

function bereichAnzeige(e) {
  return e.vers_von === e.vers_bis ? `${e.buch} ${e.kapitel},${e.vers_von}` : `${e.buch} ${e.kapitel},${e.vers_von}-${e.vers_bis}`
}

onMounted(() => { ladeQuellen(); ladeVerzeichnis() })
</script>

<template>
  <h1 class="text-3xl font-semibold tracking-tight">Kommentare</h1>
  <p class="mt-1 text-slate-500 dark:text-slate-400">
    Bibelkommentare aus gemeinfreien Quellen, je Vers oder Versbereich – unabhängig vom Fach.
  </p>

  <p v-if="loadError" class="mt-6 text-sm text-rose-600 dark:text-rose-400">{{ loadError }}</p>
  <p v-if="verzeichnisError" class="mt-2 text-sm text-rose-600 dark:text-rose-400">{{ verzeichnisError }}</p>

  <template v-if="verzeichnis.length">
    <h2 class="mb-3 mt-8 text-lg font-semibold">Lesen</h2>
    <div class="panel p-5">
      <button v-if="gewaehltesKapitel && !auswahlOffen" type="button"
              class="btn btn-outline inline-flex items-center gap-2" @click="auswahlOffen = true">
        <AppIcon name="brille" class="h-4 w-4" />
        {{ gewaehltesBuchInfo?.buch_name }} {{ gewaehltesKapitel }}
        <AppIcon name="chevron" class="h-4 w-4 opacity-60" />
      </button>

      <template v-else>
        <div v-for="r in regale" :key="r.titel" :class="r.titel === 'Neues Testament' ? 'mt-4' : ''">
          <p class="mb-2 text-sm font-medium text-slate-500 dark:text-slate-400">{{ r.titel }}</p>
          <div class="flex flex-wrap gap-1.5">
            <button v-for="b in r.buecher" :key="b.buch_index" type="button"
              :title="`${b.kapitel.length} Kapitel mit Kommentar`"
              class="rounded-full px-3 py-1.5 text-sm font-medium transition"
              :class="gewaehltesBuch === b.buch ? 'bg-primary text-white' : 'bg-backdrop text-theme-inv opacity-80 hover:opacity-100'"
              @click="buchWaehlen(b)">
              {{ b.buch_name }}
              <span class="ml-1 opacity-70">{{ b.kapitel.length }}</span>
            </button>
          </div>
        </div>

        <div v-if="gewaehltesBuchInfo" class="mt-5 border-t border-slate-200 pt-4 dark:border-slate-700">
          <p class="mb-2 text-sm font-medium">{{ gewaehltesBuchInfo.buch_name }} – Kapitel mit Kommentar</p>
          <div class="flex flex-wrap gap-1.5">
            <button v-for="n in gewaehltesBuchInfo.kapitel" :key="n" type="button"
              class="btn !h-9 !min-w-9 !px-2 !py-0 text-sm tabular-nums"
              :class="gewaehltesBuch === gewaehltesBuchInfo.buch && gewaehltesKapitel === n ? 'btn-primary' : 'btn-outline'"
              :disabled="kapitelLaedt" @click="kapitelWaehlen(gewaehltesBuchInfo.buch, n)">{{ n }}</button>
          </div>
        </div>
      </template>

      <div v-if="gewaehltesKapitel" class="mt-6">
        <h3 class="mb-3 text-xl font-semibold">{{ gewaehltesBuchInfo?.buch_name }} {{ gewaehltesKapitel }}</h3>
        <p v-if="kapitelLaedt" class="text-sm text-slate-500 dark:text-slate-400">Lädt …</p>
        <p v-else-if="kapitelFehler" class="text-sm text-rose-600 dark:text-rose-400">{{ kapitelFehler }}</p>
        <p v-else-if="!kapitelEintraege.length" class="text-sm text-slate-500 dark:text-slate-400">
          Kein Kommentar-Eintrag zu diesem Kapitel.
        </p>
        <ul v-else class="grid gap-2">
          <li v-for="e in kapitelEintraege" :key="e.id" class="rounded-lg bg-backdrop p-3 text-sm">
            <p class="font-medium text-primary">
              {{ e.quelle_titel }}<span v-if="e.quelle_sprache && e.quelle_sprache !== 'de'" class="ml-1 opacity-70">({{ e.quelle_sprache }})</span>
              <span class="font-normal opacity-70"> · Vers {{ e.vers_von }}<span v-if="e.vers_bis !== e.vers_von">–{{ e.vers_bis }}</span></span>
            </p>
            <p class="mt-1 whitespace-pre-line">{{ e.text }}</p>
          </li>
        </ul>
      </div>
    </div>
  </template>

  <h2 class="mb-3 mt-8 text-lg font-semibold">Quellen</h2>
  <div class="flex flex-wrap items-center gap-2">
    <button v-for="q in quellen" :key="q.id" type="button"
      class="rounded-full px-3 py-1.5 text-sm font-medium transition"
      :class="ausgewaehlteQuelle?.id === q.id ? 'bg-primary text-white' : 'bg-backdrop text-theme-inv opacity-80 hover:opacity-100'"
      @click="quelleWaehlen(q)">
      {{ q.titel }}<span v-if="q.sprache && q.sprache !== 'de'" class="ml-1 opacity-70">({{ q.sprache }})</span>
    </button>
    <button v-if="!neueQuelle" type="button" class="btn btn-outline !py-1.5" @click="neueQuelle = true">+ Neue Quelle</button>
    <MenuButton label="Matthew Henry" :items="[{ label: mhLaeuft ? 'Läuft …' : 'Ganze Bibel importieren', icon: 'kommentare', action: matthewHenryImportieren }]" />
  </div>
  <p v-if="mhFehler" class="mt-2 text-sm text-rose-600 dark:text-rose-400">{{ mhFehler }}</p>
  <p v-if="mhGestartet" class="mt-2 text-sm text-slate-500 dark:text-slate-400">
    Import gestartet – läuft im Hintergrund (bei der ganzen Bibel mehrere Minuten). Diese Seite später neu laden,
    um die neuen Einträge zu sehen.
  </p>

  <form v-if="neueQuelle" class="panel mt-4 grid gap-3 p-4" @submit.prevent="quelleAnlegen">
    <div class="grid gap-3 sm:grid-cols-2">
      <input v-model="quelleForm.titel" class="input" placeholder="Titel, z. B. Dächsel, Bibelwerk" aria-label="Titel" required />
      <input v-model="quelleForm.autor" class="input" placeholder="Autor" aria-label="Autor" />
    </div>
    <div class="grid gap-3 sm:grid-cols-2">
      <input v-model="quelleForm.lizenz" class="input" placeholder="Lizenz, z. B. gemeinfrei" aria-label="Lizenz" />
      <select v-model="quelleForm.sprache" class="input" aria-label="Sprache">
        <option value="de">Deutsch</option>
        <option value="en">Englisch</option>
      </select>
    </div>
    <input v-model="quelleForm.quell_url" class="input" placeholder="Quell-URL (optional)" aria-label="Quell-URL" />
    <input v-model="quelleForm.namensnennung" class="input" placeholder="Namensnennung für Zitate (optional)" aria-label="Namensnennung" />
    <div>
      <button class="btn btn-primary">Quelle anlegen</button>
      <button type="button" class="btn btn-ghost ml-2" @click="neueQuelle = false; quelleForm = blankQuelle()">Abbrechen</button>
      <span v-if="quelleError" class="ml-3 text-sm text-rose-600 dark:text-rose-400">{{ quelleError }}</span>
    </div>
  </form>

  <EmptyState v-if="!loadError && !quellen.length && !neueQuelle" class="mt-6" title="Noch keine Quelle"
    text="Lege die erste Kommentar-Quelle an, z. B. Dächsels Bibelwerk.">
    <button class="btn btn-primary" @click="neueQuelle = true">Erste Quelle anlegen</button>
  </EmptyState>

  <div v-if="ausgewaehlteQuelle" class="panel mt-6 p-5">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <p class="text-lg font-semibold">{{ ausgewaehlteQuelle.titel }}</p>
        <p v-if="ausgewaehlteQuelle.autor" class="text-sm text-slate-500 dark:text-slate-400">{{ ausgewaehlteQuelle.autor }}</p>
        <p v-if="ausgewaehlteQuelle.namensnennung" class="mt-1 text-xs italic text-slate-500 dark:text-slate-400">
          {{ ausgewaehlteQuelle.namensnennung }}
        </p>
        <a v-if="ausgewaehlteQuelle.quell_url" :href="ausgewaehlteQuelle.quell_url" target="_blank"
          class="text-xs text-primary hover:underline">Quelle öffnen</a>
      </div>
      <button class="btn btn-danger !px-2.5 !py-1 shrink-0" @click="quelleLoeschen(ausgewaehlteQuelle)">Quelle löschen</button>
    </div>

    <div class="mt-4 flex flex-wrap items-center justify-between gap-2">
      <h2 class="font-semibold">Einträge</h2>
      <div class="flex gap-2">
        <button v-if="!textForm" type="button" class="btn btn-outline !py-1.5" @click="textForm = true">+ Text einfügen</button>
        <button v-if="!neuerEintrag" type="button" class="btn btn-outline !py-1.5" @click="neuerEintrag = true">+ Neuer Eintrag</button>
      </div>
    </div>

    <div v-if="textForm" class="mt-3 grid gap-2 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
      <p class="text-sm text-slate-500 dark:text-slate-400">
        Eigenen Kommentartext einfügen (z. B. abgeschrieben aus einem Buch, das du besitzt). Jede
        Zeile, die mit einer Versnummer beginnt (z. B. „16.“, „16-18:“, „16)“), startet ein neues
        Stück – Fortsetzungszeilen ohne Nummer gehören zum vorigen Stück.
      </p>
      <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <input v-model="textBuch" class="input" placeholder="Buch, z. B. Joh" aria-label="Buch" />
        <input v-model="textKapitel" type="number" min="1" class="input" placeholder="Kapitel" aria-label="Kapitel" />
      </div>
      <textarea v-model="textRoh" class="input" rows="6" placeholder="16. Erster Vers-Kommentar&#10;17. Zweiter Vers-Kommentar" aria-label="Eingefügter Text" />
      <div>
        <button type="button" class="btn btn-primary !py-1.5" :disabled="textLaedt || !textBuch || !textKapitel || !textRoh"
          @click="textVorschau">{{ textLaedt ? 'Erkenne …' : 'Erkennen' }}</button>
        <button type="button" class="btn btn-ghost ml-2 !py-1.5"
          @click="textForm = false; textBuch = ''; textKapitel = ''; textRoh = ''; vorschlaege = []; textFehler = ''">Abbrechen</button>
        <span v-if="textFehler" class="ml-3 text-sm text-rose-600 dark:text-rose-400">{{ textFehler }}</span>
      </div>

      <ul v-if="vorschlaege.length" class="mt-2 grid gap-2">
        <li v-for="(v, i) in vorschlaege" :key="i" class="rounded-lg bg-backdrop p-3">
          <div class="flex flex-wrap items-center gap-2">
            <input type="checkbox" v-model="v.uebernehmen" :aria-label="`Stück ${i + 1} übernehmen`" />
            <input v-model="v.vers_von" type="number" min="1" class="input !w-20 !py-1" aria-label="Vers von" />
            <span class="text-sm opacity-60">bis</span>
            <input v-model="v.vers_bis" type="number" min="1" class="input !w-20 !py-1" aria-label="Vers bis" />
          </div>
          <textarea v-model="v.text" class="input mt-2" rows="3" aria-label="Kommentartext" />
        </li>
      </ul>
      <button v-if="vorschlaege.length" type="button" class="btn btn-primary !py-1.5 justify-self-start"
        @click="vorschlaegeSpeichern">{{ vorschlaege.filter((v) => v.uebernehmen).length }} Einträge anlegen</button>
    </div>

    <form v-if="neuerEintrag" class="mt-3 grid gap-2" @submit.prevent="eintragAnlegen">
      <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <input v-model="eintragForm.buch" class="input" placeholder="Buch, z. B. Joh" aria-label="Buch" required />
        <input v-model="eintragForm.kapitel" type="number" min="1" class="input" placeholder="Kapitel" aria-label="Kapitel" required />
        <input v-model="eintragForm.vers_von" type="number" min="1" class="input" placeholder="Vers (von)" aria-label="Vers von" required />
        <input v-model="eintragForm.vers_bis" type="number" min="1" class="input" placeholder="bis (optional)" aria-label="Vers bis" />
      </div>
      <textarea v-model="eintragForm.text" class="input" rows="4" placeholder="Kommentartext" aria-label="Kommentartext" required />
      <div>
        <button class="btn btn-primary !py-1.5">Eintrag anlegen</button>
        <button type="button" class="btn btn-ghost ml-2 !py-1.5" @click="neuerEintrag = false; eintragForm = blankEintrag()">Abbrechen</button>
        <span v-if="eintragError" class="ml-3 text-sm text-rose-600 dark:text-rose-400">{{ eintragError }}</span>
      </div>
    </form>

    <p v-if="eintraegeError" class="mt-3 text-sm text-rose-600 dark:text-rose-400">{{ eintraegeError }}</p>
    <ul v-if="eintraege.length" class="mt-3 grid gap-2">
      <li v-for="e in eintraege" :key="e.id" class="rounded-lg bg-backdrop p-3">
        <div class="flex items-start justify-between gap-2">
          <p class="text-sm font-semibold text-primary">{{ bereichAnzeige(e) }}</p>
          <button class="btn btn-ghost !p-1 shrink-0" :aria-label="`${bereichAnzeige(e)} löschen`" @click="eintragLoeschen(e)">
            <AppIcon name="papierkorb" class="h-3.5 w-3.5" />
          </button>
        </div>
        <p class="mt-1 whitespace-pre-line text-sm">{{ e.text }}</p>
      </li>
    </ul>
    <p v-else-if="!eintraegeError" class="mt-3 text-sm text-slate-500 dark:text-slate-400">Noch kein Eintrag zu dieser Quelle.</p>
  </div>
</template>
