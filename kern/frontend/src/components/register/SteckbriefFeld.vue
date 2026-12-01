<script setup>
import { computed } from 'vue'
import AppIcon from '../ui/AppIcon.vue'

// Eingabe für ein Feld des Steckbriefs, je nach Typ. Werte wie im Register-Dienst (register/STECKBRIEF.md):
// person/ort = Liste von Eintrags-IDs, bibelstelle = Liste von Stellen (hier als ein Text „…; …“ bearbeitet),
// beziehungen = [{ art, person_id, name }], ereignisse = [{ text, stellen }].
const props = defineProps({
  feld: { type: Object, required: true },
  modelValue: { default: null },
  personen: { type: Array, default: () => [] }, // [{ id, name }]
  orte: { type: Array, default: () => [] },
  eigeneId: { type: String, default: '' },      // die Person selbst nicht als Verweis anbieten
})
const emit = defineEmits(['update:modelValue'])
const set = (v) => emit('update:modelValue', v)
const id = computed(() => `feld-${props.feld.id}`)

const liste = computed(() => (Array.isArray(props.modelValue) ? props.modelValue : props.modelValue ? [props.modelValue] : []))
const auswahlListe = computed(() => (props.feld.typ === 'ort' ? props.orte : props.personen.filter((p) => p.id !== props.eigeneId)))
const nameVon = (eid) => [...props.personen, ...props.orte].find((x) => x.id === eid)?.name || '(gelöscht)'

function verweisDazu(ev) {
  const v = ev.target.value
  ev.target.value = ''
  if (!v) return
  set(props.feld.mehrfach ? [...liste.value.filter((x) => x !== v), v] : [v])
}
function verweisWeg(v) { set(liste.value.filter((x) => x !== v)) }

function auswahlUmschalten(o) {
  const l = liste.value
  set(l.includes(o) ? l.filter((x) => x !== o) : [...l, o])
}

// Beziehungen und Ereignisse: Zeilen bearbeiten, eine leere Zeile zum Ergänzen
const zeilen = computed(() => (Array.isArray(props.modelValue) ? props.modelValue : []))
function zeileSetzen(i, aenderung) { set(zeilen.value.map((z, j) => (j === i ? { ...z, ...aenderung } : z))) }
function zeileDazu() {
  set([...zeilen.value, props.feld.typ === 'beziehungen' ? { art: '', person_id: '', name: '' } : { text: '', stellen: '' }])
}
function zeileWeg(i) { set(zeilen.value.filter((_, j) => j !== i)) }
function beziehungPerson(i, wert) {
  // Auswahl aus dem Register oder freier Name (wenn die Person nicht im Register steht)
  if (wert.startsWith('id:')) zeileSetzen(i, { person_id: wert.slice(3), name: '' })
  else zeileSetzen(i, { person_id: '', name: '' })
}
const ARTEN = ['Vater', 'Mutter', 'Sohn', 'Tochter', 'Bruder', 'Schwester', 'Ehemann', 'Ehefrau', 'Großvater', 'Enkel', 'Onkel', 'Neffe', 'Nachfolger', 'Vorgänger', 'Lehrer', 'Schüler']
</script>

<template>
  <div class="min-w-0">
    <label :for="id" class="mb-1 block text-sm font-medium">{{ feld.name }}</label>

    <input v-if="feld.typ === 'text'" :id="id" class="input" :value="modelValue ?? ''" @input="set($event.target.value)" />
    <textarea v-else-if="feld.typ === 'langtext'" :id="id" class="input min-h-24" rows="4" :value="modelValue ?? ''"
      @input="set($event.target.value)" />
    <input v-else-if="feld.typ === 'zahl'" :id="id" class="input" inputmode="decimal" :value="modelValue ?? ''"
      @input="set($event.target.value)" />
    <input v-else-if="feld.typ === 'datum'" :id="id" type="date" class="input" :value="modelValue ?? ''"
      @input="set($event.target.value)" />

    <template v-else-if="feld.typ === 'auswahl'">
      <div v-if="feld.mehrfach" :id="id" class="flex flex-wrap gap-2" role="group" :aria-label="feld.name">
        <button v-for="o in feld.optionen" :key="o" type="button" class="btn !px-3 !py-1.5"
          :class="liste.includes(o) ? 'btn-primary' : 'btn-outline'" :aria-pressed="liste.includes(o)" @click="auswahlUmschalten(o)">
          {{ o }}
        </button>
      </div>
      <select v-else :id="id" class="input" :value="modelValue ?? ''" @change="set($event.target.value)">
        <option value="">–</option>
        <option v-for="o in feld.optionen" :key="o" :value="o">{{ o }}</option>
      </select>
    </template>

    <template v-else-if="feld.typ === 'person' || feld.typ === 'ort'">
      <div v-if="liste.length" class="mb-2 flex flex-wrap gap-1.5">
        <span v-for="v in liste" :key="v" class="inline-flex items-center gap-1 rounded-lg bg-teal-50 py-0.5 pl-2 text-sm text-teal-800 dark:bg-teal-500/10 dark:text-teal-300">
          {{ nameVon(v) }}
          <button type="button" class="grid h-7 w-7 place-items-center rounded-lg" :aria-label="`${nameVon(v)} entfernen`" @click="verweisWeg(v)">
            <AppIcon name="x" class="h-3.5 w-3.5" />
          </button>
        </span>
      </div>
      <select v-if="feld.mehrfach || !liste.length" :id="id" class="input" @change="verweisDazu">
        <option value="">{{ feld.typ === 'ort' ? 'Ort aus dem Ortsregister wählen …' : 'Person wählen …' }}</option>
        <option v-for="x in auswahlListe" :key="x.id" :value="x.id">{{ x.name }}</option>
      </select>
      <p v-if="!auswahlListe.length" class="mt-1 text-xs opacity-60">
        {{ feld.typ === 'ort' ? 'Es gibt noch kein Ortsregister mit Einträgen.' : 'Es gibt noch keine anderen Personen.' }}
      </p>
    </template>

    <input v-else-if="feld.typ === 'bibelstelle'" :id="id" class="input" :value="liste.join('; ')"
      :placeholder="feld.mehrfach ? 'z. B. 1Mo 12,1-3; Hebr 11,8' : 'z. B. 1Mo 12,1-3'" @input="set($event.target.value)" />

    <div v-else-if="feld.typ === 'beziehungen'" :id="id" class="grid gap-2">
      <div v-for="(z, i) in zeilen" :key="i" class="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)_2.5rem] items-start gap-1.5">
        <input class="input !px-2.5" :value="z.art" list="beziehungs-arten" placeholder="z. B. Vater"
          :aria-label="`Art der Beziehung ${i + 1}`" @input="zeileSetzen(i, { art: $event.target.value })" />
        <div class="grid gap-1.5">
          <select class="input !px-2.5" :value="z.person_id ? 'id:' + z.person_id : 'frei'" :aria-label="`Person ${i + 1}`"
            @change="beziehungPerson(i, $event.target.value)">
            <option value="frei">Name frei eingeben …</option>
            <option v-for="p in personen.filter((p) => p.id !== eigeneId)" :key="p.id" :value="'id:' + p.id">{{ p.name }}</option>
          </select>
          <input v-if="!z.person_id" class="input !px-2.5" :value="z.name" placeholder="Name"
            :aria-label="`Name ${i + 1}`" @input="zeileSetzen(i, { name: $event.target.value })" />
        </div>
        <button type="button" class="grid h-10 w-10 place-items-center rounded-lg text-rose-600 dark:text-rose-400"
          :aria-label="`Beziehung ${i + 1} entfernen`" @click="zeileWeg(i)"><AppIcon name="x" class="h-4 w-4" /></button>
      </div>
      <datalist id="beziehungs-arten"><option v-for="a in ARTEN" :key="a" :value="a" /></datalist>
      <button type="button" class="btn btn-ghost justify-self-start !px-2 !py-1.5 text-teal-700 dark:text-teal-300" @click="zeileDazu">+ Beziehung</button>
    </div>

    <div v-else-if="feld.typ === 'ereignisse'" :id="id" class="grid gap-2">
      <div v-for="(z, i) in zeilen" :key="i" class="grid grid-cols-[minmax(0,1fr)_2.5rem] items-start gap-1.5">
        <div class="grid gap-1.5">
          <input class="input !px-2.5" :value="z.text" placeholder="Was geschah?" :aria-label="`Ereignis ${i + 1}`"
            @input="zeileSetzen(i, { text: $event.target.value })" />
          <input class="input !px-2.5" :value="z.stellen" placeholder="Bibelstellen, z. B. 1Mo 12,1-3"
            :aria-label="`Bibelstellen zu Ereignis ${i + 1}`" @input="zeileSetzen(i, { stellen: $event.target.value })" />
        </div>
        <button type="button" class="grid h-10 w-10 place-items-center rounded-lg text-rose-600 dark:text-rose-400"
          :aria-label="`Ereignis ${i + 1} entfernen`" @click="zeileWeg(i)"><AppIcon name="x" class="h-4 w-4" /></button>
      </div>
      <button type="button" class="btn btn-ghost justify-self-start !px-2 !py-1.5 text-teal-700 dark:text-teal-300" @click="zeileDazu">+ Ereignis</button>
    </div>
  </div>
</template>
