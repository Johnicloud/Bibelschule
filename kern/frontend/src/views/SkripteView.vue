<script setup>
import { computed, inject, onMounted, ref } from 'vue'
import AppIcon from '../components/ui/AppIcon.vue'
import EmptyState from '../components/ui/EmptyState.vue'

// Fachübergreifende Übersicht über Skripte: der Skripte-Dienst selbst hat schon alles, was hier gebraucht
// wird (GET /api/skripte ohne subject_id liefert alle Fächer), nur noch keine eigene Seite dafür – bisher nur
// je Fach über dessen Reiter erreichbar (eigene Oberfläche des Diensts, SkriptePanel/ui.html). Diese Seite
// bringt kein eigenes OCR/Fragen-Lesen mit (das bleibt die reichhaltigere Werkzeugkiste im Fach-Reiter),
// sondern nur Durchsuchen/Hochladen/Herunterladen/Löschen über alle Fächer hinweg.
const skripte = inject('skripte')
const subjects = inject('subjects')

const liste = ref([])
const subjectNamen = ref({})
const loadError = ref('')

const hochladenOffen = ref(false)
const hochladenSubject = ref('')
const hochladenFehler = ref('')
const laedtHoch = ref(false)
const dateiInput = ref(null)

async function load() {
  try {
    const [dateien, faecher] = await Promise.all([skripte.alle(), subjects.list()])
    liste.value = dateien
    subjectNamen.value = Object.fromEntries(faecher.map((f) => [f.id, f.name]))
    if (!hochladenSubject.value && faecher.length) hochladenSubject.value = faecher[0].id
    loadError.value = ''
  } catch (e) { loadError.value = e.message }
}

function fachName(s) { return subjectNamen.value[s.subject_id] || '(unbekanntes Fach)' }

function groesseAnzeige(bytes) {
  if (bytes == null) return ''
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

async function dateiGewaehlt(e) {
  const datei = e.target.files[0]
  e.target.value = ''
  if (!datei || !hochladenSubject.value) return
  hochladenFehler.value = ''
  laedtHoch.value = true
  try {
    await skripte.hochladen(hochladenSubject.value, datei)
    hochladenOffen.value = false
    await load()
  } catch (err) { hochladenFehler.value = err.message }
  finally { laedtHoch.value = false }
}

async function loeschen(s) {
  if (!confirm(`„${s.dateiname}“ (${fachName(s)}) löschen?`)) return
  await skripte.loeschen(s.id)
  await load()
}

const subjectListe = computed(() => Object.entries(subjectNamen.value).map(([id, name]) => ({ id, name })))

onMounted(load)
</script>

<template>
  <h1 class="text-3xl font-semibold tracking-tight">Skripte</h1>
  <p class="mt-1 text-slate-500 dark:text-slate-400">
    Alle hochgeladenen Dateien aller Fächer an einer Stelle. Texterkennung, Fragen → Karteikarten und Vorschau
    bleiben im jeweiligen Fach (Reiter „Skripte") – hier nur Durchsuchen, Hochladen, Herunterladen und Löschen
    fachübergreifend.
  </p>

  <p v-if="loadError" class="mt-6 text-sm text-rose-600 dark:text-rose-400">{{ loadError }}</p>

  <div class="mt-6 flex flex-wrap items-center gap-2">
    <button v-if="!hochladenOffen" type="button" class="btn btn-primary" @click="hochladenOffen = true">+ Datei hochladen</button>
  </div>

  <form v-if="hochladenOffen" class="panel mt-4 grid gap-3 p-4" @submit.prevent>
    <div>
      <label class="mb-1 block text-sm text-slate-500 dark:text-slate-400">Fach</label>
      <select v-model="hochladenSubject" class="input">
        <option v-for="f in subjectListe" :key="f.id" :value="f.id">{{ f.name }}</option>
      </select>
    </div>
    <label class="btn btn-outline inline-flex w-fit cursor-pointer">
      {{ laedtHoch ? 'Lädt hoch …' : 'Datei wählen' }}
      <input ref="dateiInput" type="file" class="hidden" :disabled="laedtHoch || !hochladenSubject" @change="dateiGewaehlt" />
    </label>
    <p v-if="hochladenFehler" class="text-sm text-rose-600 dark:text-rose-400">{{ hochladenFehler }}</p>
    <button type="button" class="btn btn-ghost w-fit" @click="hochladenOffen = false">Abbrechen</button>
  </form>

  <EmptyState v-if="!loadError && !liste.length" class="mt-6" title="Noch keine Datei"
    text="Lade die erste Datei zu einem Fach hoch." />

  <ul v-else class="mt-6 grid gap-2">
    <li v-for="s in liste" :key="s.id" class="panel flex items-center justify-between gap-3 p-3">
      <div class="min-w-0">
        <a :href="skripte.dateiUrl(s.id)" target="_blank" class="truncate font-medium text-primary hover:underline">
          {{ s.dateiname }}
        </a>
        <p class="truncate text-sm text-slate-500 dark:text-slate-400">
          {{ fachName(s) }}<span v-if="s.groesse != null"> · {{ groesseAnzeige(s.groesse) }}</span>
        </p>
      </div>
      <button class="btn btn-ghost !p-1.5 shrink-0" :aria-label="`${s.dateiname} löschen`" @click="loeschen(s)">
        <AppIcon name="papierkorb" class="h-3.5 w-3.5" />
      </button>
    </li>
  </ul>
</template>
