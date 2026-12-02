<script setup>
// Abschnitt „Beziehungen“ im Steckbrief: Personen verknüpfen (Ehe, Eltern/Kinder, Geschwister …), gruppiert nach
// Art, Namen springen zum Steckbrief der anderen Person. Die Gegenrichtung zeigt der Dienst bei der anderen Person
// von selbst (Ehefrau Sara bei Abraham = Ehemann Abraham bei Sara). Modell: register/BEZIEHUNGEN.md
import { computed, inject, onMounted, ref, watch } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import PersonenAuswahl from './PersonenAuswahl.vue'
import FamilienAnsicht from './FamilienAnsicht.vue'
import BibelstelleDialog from '../bibel/BibelstelleDialog.vue'
import { beziehungsGruppen, beziehungsOptionen, familie } from '../../application/registerService'

const props = defineProps({
  person: { type: Object, required: true },  // { id, name }
  subjectId: { type: String, required: true },
  personen: { type: Array, default: () => [] }, // aus registerService.personenUndOrte()
})
const emit = defineEmits(['oeffnen', 'personNeu', 'changed'])
const register = inject('register')

const laedt = ref(true)
const fehler = ref('')
const arten = ref([])
const daten = ref({ person: { geschlecht: '' }, beziehungen: [] })
const gruppen = computed(() => beziehungsGruppen(daten.value.beziehungen))
const fam = computed(() => familie(daten.value.beziehungen))
const optionen = computed(() => beziehungsOptionen(arten.value))
const optionsGruppen = computed(() => {
  const g = []
  for (const o of optionen.value) {
    let x = g.find((y) => y.name === o.gruppe)
    if (!x) g.push((x = { name: o.gruppe, optionen: [] }))
    x.optionen.push(o)
  }
  return g
})
const bibelStelle = ref('')

async function laden() {
  laedt.value = true
  fehler.value = ''
  try {
    const [a, d] = await Promise.all([register.beziehungsarten(props.subjectId), register.beziehungen(props.person.id)])
    arten.value = a
    daten.value = d
  } catch (e) { fehler.value = e.message }
  laedt.value = false
}
onMounted(laden)
watch(() => props.person.id, () => { abbrechen(); laden() })

async function geschlechtSetzen(g) {
  fehler.value = ''
  try { daten.value = await register.setGeschlecht(props.person.id, g); emit('changed') } catch (e) { fehler.value = e.message }
}

// Formular: neue Beziehung oder bearbeiten
const formular = ref(null) // { id, option, andere: {id,name} | null, neuName, stellen, notiz }
const auswahl = ref(null)
function neueBeziehung() {
  formular.value = { id: '', option: '', andere: null, neuName: '', stellen: '', notiz: '' }
  eigeneArt.value = null
}
function bearbeiten(b) {
  const passend = optionen.value.filter((o) => o.art_id === b.art_id && o.seite === (b.gegenseitig ? 'a' : b.seite))
  const option = passend.find((o) => o.geschlecht === b.andere.geschlecht) || passend.find((o) => o.geschlecht === '') || passend[0]
  formular.value = { id: b.id, option: option?.schluessel || '', andere: { id: b.andere.id, name: b.andere.name },
    neuName: '', stellen: b.stellen.join('; '), notiz: b.notiz }
  eigeneArt.value = null
}
function abbrechen() { formular.value = null; eigeneArt.value = null }
function personGewaehlt(e) { formular.value.andere = { id: e.id, name: e.name }; formular.value.neuName = '' }
function personNeu(name) { formular.value.andere = { id: '', name }; formular.value.neuName = name }

const speichert = ref(false)
async function speichern() {
  const f = formular.value
  const o = optionen.value.find((x) => x.schluessel === f.option)
  if (!o) { fehler.value = 'Bitte wählen, wie die Person zu ' + props.person.name + ' steht.'; return }
  if (!f.andere) { fehler.value = 'Bitte eine Person wählen.'; return }
  fehler.value = ''
  speichert.value = true
  try {
    daten.value = await register.saveBeziehung(f.id, { person_id: props.person.id, art_id: o.art_id, seite: o.seite,
      geschlecht: o.geschlecht, andere_id: f.andere.id, neue_person: f.andere.id ? '' : f.neuName,
      stellen: f.stellen, notiz: f.notiz })
    if (!f.andere.id) emit('personNeu')
    emit('changed')
    formular.value = null
  } catch (e) { fehler.value = e.message } finally { speichert.value = false }
}
async function loeschen(b) {
  if (!confirm(`Beziehung „${b.rolle}: ${b.andere.name}“ löschen? Sie verschwindet auch bei ${b.andere.name}.`)) return
  fehler.value = ''
  try { await register.deleteBeziehung(b.id); await laden(); emit('changed') } catch (e) { fehler.value = e.message }
}

// Eigene Arten
const eigeneArt = ref(null) // { rolleA, rolleB, gegenseitig }
const eigeneArten = computed(() => arten.value.filter((a) => !a.standard))
async function artAnlegen() {
  fehler.value = ''
  try {
    const a = await register.createBeziehungsart(props.subjectId, eigeneArt.value)
    arten.value = await register.beziehungsarten(props.subjectId)
    if (formular.value) formular.value.option = `${a.id}|a|`
    eigeneArt.value = null
  } catch (e) { fehler.value = e.message }
}
async function artLoeschen(a) {
  if (!confirm(`Beziehungsart „${a.name}“ löschen?`)) return
  fehler.value = ''
  try {
    await register.deleteBeziehungsart(a.id)
  } catch (e) {
    if (!confirm(`${e.message}\n\nArt und diese Beziehungen endgültig löschen?`)) return
    try { await register.deleteBeziehungsart(a.id, true) } catch (e2) { fehler.value = e2.message; return }
  }
  await laden()
  emit('changed')
}
const ausschliessen = computed(() => [props.person.id])
</script>

<template>
  <section class="rounded-xl border border-highlight p-3" aria-label="Beziehungen">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <h3 class="text-sm font-semibold">Beziehungen</h3>
      <div class="flex items-center gap-1 text-xs" role="group" aria-label="Geschlecht">
        <button v-for="[g, t] in [['m', 'Mann'], ['w', 'Frau'], ['', 'offen']]" :key="g" type="button"
          class="btn !rounded-full !px-2.5 !py-1 text-xs" :class="daten.person.geschlecht === g ? 'btn-primary' : 'btn-outline'"
          :aria-pressed="daten.person.geschlecht === g" :title="`Geschlecht: ${t} (für Ehemann/Ehefrau, Vater/Mutter …)`"
          @click="geschlechtSetzen(g)">{{ t }}</button>
      </div>
    </div>

    <p v-if="laedt" class="mt-2 text-sm opacity-60">Lädt …</p>
    <template v-else>
      <FamilienAnsicht v-if="!fam.leer" class="mt-3" :person="person" :familie="fam" @oeffnen="emit('oeffnen', $event)" />

      <p v-if="!gruppen.length && !formular" class="mt-2 text-sm opacity-60">Noch keine Beziehungen, z. B. Ehepartner, Eltern, Kinder.</p>
      <dl class="mt-2 grid gap-2">
        <div v-for="g in gruppen" :key="g.key">
          <dt class="text-xs font-medium uppercase tracking-wide opacity-60">{{ g.titel }}</dt>
          <dd v-for="b in g.eintraege" :key="b.id" class="flex items-start gap-1 border-b border-highlight/60 py-1 last:border-0">
            <div class="min-w-0 flex-1">
              <button type="button" class="break-words text-left font-medium text-primary hover:underline"
                :title="`Steckbrief von ${b.andere.name} öffnen`" @click="emit('oeffnen', b.andere)">
                {{ b.andere.name }}
              </button>
              <span v-if="g.titel === b.mehrzahl && b.rolle !== b.mehrzahl" class="ml-1 text-xs opacity-60">({{ b.rolle }})</span>
              <div v-if="b.stellen.length || b.notiz" class="flex flex-wrap gap-x-2 text-xs">
                <button v-for="s in b.stellen" :key="s" type="button" class="text-teal-700 underline dark:text-teal-300"
                  :title="`${s} lesen`" @click="bibelStelle = s">{{ s }}</button>
                <span v-if="b.notiz" class="break-words opacity-70">{{ b.notiz }}</span>
              </div>
            </div>
            <button type="button" class="grid h-9 w-9 shrink-0 place-items-center rounded-lg opacity-70 hover:bg-backdrop hover:opacity-100"
              :aria-label="`Beziehung zu ${b.andere.name} bearbeiten`" title="Bearbeiten" @click="bearbeiten(b)">
              <AppIcon name="stift" class="h-4 w-4" />
            </button>
            <button type="button" class="grid h-9 w-9 shrink-0 place-items-center rounded-lg text-rose-600 hover:bg-backdrop dark:text-rose-400"
              :aria-label="`Beziehung zu ${b.andere.name} löschen`" title="Löschen" @click="loeschen(b)">
              <AppIcon name="x" class="h-4 w-4" />
            </button>
          </dd>
        </div>
      </dl>

      <form v-if="formular" class="mt-3 grid gap-2 rounded-xl bg-backdrop p-3" @submit.prevent="speichern">
        <p class="text-sm font-semibold">{{ formular.id ? 'Beziehung ändern' : 'Neue Beziehung' }}</p>
        <label class="grid gap-1 text-sm">
          <span>{{ formular.andere?.name || 'Die Person' }} ist für {{ person.name }} …</span>
          <select v-model="formular.option" class="input" aria-label="Art der Beziehung">
            <option value="" disabled>bitte wählen</option>
            <optgroup v-for="g in optionsGruppen" :key="g.name" :label="g.name">
              <option v-for="o in g.optionen" :key="o.schluessel" :value="o.schluessel">{{ o.titel }}</option>
            </optgroup>
          </select>
        </label>
        <button v-if="!eigeneArt" type="button" class="justify-self-start text-xs underline opacity-70" @click="eigeneArt = { rolleA: '', rolleB: '', gegenseitig: false }">
          Eigene Art anlegen (z. B. Onkel ↔ Neffe)
        </button>
        <div v-else class="grid gap-2 rounded-lg border border-highlight p-2">
          <div class="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-1.5">
            <input v-model="eigeneArt.rolleA" class="input !px-2.5" placeholder="z. B. Onkel" aria-label="Bezeichnung" />
            <span v-if="!eigeneArt.gegenseitig" aria-hidden="true">↔</span>
            <input v-if="!eigeneArt.gegenseitig" v-model="eigeneArt.rolleB" class="input !px-2.5" placeholder="z. B. Neffe / Nichte" aria-label="Gegenrichtung" />
          </div>
          <label class="flex items-center gap-2 text-sm"><input v-model="eigeneArt.gegenseitig" type="checkbox" class="h-5 w-5" /> gegenseitig (z. B. Freund)</label>
          <div class="flex flex-wrap gap-2">
            <button type="button" class="btn btn-outline !py-1.5" :disabled="!eigeneArt.rolleA.trim()" @click="artAnlegen">Art anlegen</button>
            <button type="button" class="btn btn-ghost !py-1.5" @click="eigeneArt = null">Abbrechen</button>
          </div>
          <ul v-if="eigeneArten.length" class="grid gap-1 text-sm">
            <li v-for="a in eigeneArten" :key="a.id" class="flex items-center gap-1">
              <span class="min-w-0 flex-1 break-words">{{ a.name }}</span>
              <button type="button" class="grid h-8 w-8 place-items-center rounded-lg text-rose-600 dark:text-rose-400"
                :aria-label="`Art ${a.name} löschen`" @click="artLoeschen(a)"><AppIcon name="x" class="h-3.5 w-3.5" /></button>
            </li>
          </ul>
        </div>

        <div v-if="formular.andere" class="flex items-center gap-1.5">
          <span class="inline-flex min-w-0 items-center gap-1 rounded-lg bg-teal-50 py-0.5 pl-2 text-sm text-teal-800 dark:bg-teal-500/10 dark:text-teal-300">
            <span class="break-words">{{ formular.andere.name }}</span><span v-if="!formular.andere.id" class="text-xs opacity-70">(neu)</span>
            <button type="button" class="grid h-8 w-8 shrink-0 place-items-center rounded-lg" aria-label="Andere Person wählen"
              @click="formular.andere = null"><AppIcon name="x" class="h-3.5 w-3.5" /></button>
          </span>
        </div>
        <PersonenAuswahl v-else ref="auswahl" :eintraege="personen" :ausschliessen="ausschliessen" neu-erlaubt
          label="Person suchen" placeholder="Person suchen oder neu eingeben …" @gewaehlt="personGewaehlt" @neu="personNeu" />

        <input v-model="formular.stellen" class="input" placeholder="Bibelstellen (optional), z. B. 1Mo 20,12" aria-label="Bibelstellen" />
        <input v-model="formular.notiz" class="input" placeholder="Notiz (optional), z. B. zweite Frau" aria-label="Notiz" />
        <div class="flex flex-wrap gap-2">
          <button class="btn btn-primary" :disabled="speichert">Speichern</button>
          <button type="button" class="btn btn-ghost" @click="abbrechen">Abbrechen</button>
        </div>
      </form>
      <button v-else type="button" class="btn btn-ghost mt-1 !px-2 !py-1.5 text-teal-700 dark:text-teal-300" @click="neueBeziehung">
        <AppIcon name="plus" class="h-4 w-4" /> Beziehung
      </button>
      <p v-if="fehler" class="mt-2 text-sm text-rose-600 dark:text-rose-400" role="alert">{{ fehler }}</p>
    </template>
    <BibelstelleDialog v-if="bibelStelle" :text="bibelStelle" @schliessen="bibelStelle = ''" />
  </section>
</template>
