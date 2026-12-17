<script setup>
import { computed, inject, onMounted, ref, watch } from 'vue'
import EmptyState from '../components/ui/EmptyState.vue'
import CardForm from '../components/cards/CardForm.vue'
import SetLeiste from '../components/cards/SetLeiste.vue'
import CardItem from '../components/cards/CardItem.vue'
import { KINDS } from '../domain/kinds'

const service = inject('service')

const decks = ref([])
const cards = ref([])
const q = ref('')
const deckFilter = ref('')
const kindFilter = ref('')
const setFilter = ref('')
const bearbeitetId = ref(null)
// Ist ein Fach gewählt, lassen sich seine Sets hier verwalten (dieselbe Leiste wie im Fach-Reiter)
const gewaehltesFach = computed(() => decks.value.find((d) => d.id === deckFilter.value) || null)
watch(deckFilter, () => { setFilter.value = '' })
const ohneSetImFach = computed(() => cards.value.filter((c) => c.deck_id === deckFilter.value && !c.set_name).length)
const onlyDue = ref(false)
const error = ref('')

async function load() {
  try {
    ;[decks.value, cards.value] = await Promise.all([service.listDecks(), service.allCards()])
    error.value = ''
  } catch (e) { error.value = e.message }
}
async function gespeichert() { bearbeitetId.value = null; await load() }
// Sets des gewählten Fachs (oder aller Fächer): zur Auswahl im Filter
const setOptionen = computed(() => {
  const quellen = deckFilter.value ? decks.value.filter((d) => d.id === deckFilter.value) : decks.value
  return [...new Set(quellen.flatMap((d) => (d.sets || []).map((s) => s.name)))].sort((a, b) => a.localeCompare(b, 'de'))
})
const setsDesFachs = (deckId) => (decks.value.find((d) => d.id === deckId)?.sets || []).map((s) => s.name)
async function remove(card) {
  await service.deleteCard(card.deck_id, card.id)
  await load()
}

const filtered = computed(() => {
  const term = q.value.trim().toLowerCase()
  return cards.value.filter((c) =>
    (!deckFilter.value || c.deck_id === deckFilter.value) &&
    (!kindFilter.value || c.kind === kindFilter.value) &&
    (!setFilter.value || (setFilter.value === '__ohne__' ? !c.set_name : c.set_name === setFilter.value)) &&
    (!onlyDue.value || c.is_due) &&
    (!term || `${c.front} ${c.back}`.toLowerCase().includes(term)))
})

// Auf Wunsch zeigt diese Seite nur noch Sets (je Fach eine Kachel), nicht mehr jede Karte einzeln in einer
// langen Liste – Klick auf ein Set öffnet erst dann die Karten darunter, wie beim Reiter Karteikarten im Fach.
const deckName = (id) => decks.value.find((d) => d.id === id)?.name || '?'
const gruppen = computed(() => {
  const nach = new Map()
  for (const c of filtered.value) {
    const key = `${c.deck_id}::${c.set_name || ''}`
    if (!nach.has(key)) nach.set(key, { key, deckId: c.deck_id, setName: c.set_name || '', karten: [] })
    nach.get(key).karten.push(c)
  }
  return [...nach.values()]
    .map((g) => ({ ...g, faelligeAnzahl: g.karten.filter((c) => c.is_due).length }))
    .sort((a, b) => deckName(a.deckId).localeCompare(deckName(b.deckId), 'de') || a.setName.localeCompare(b.setName, 'de'))
})
const offenesSet = ref('')
function setOeffnen(key) { offenesSet.value = offenesSet.value === key ? '' : key }
watch(gruppen, (liste) => { if (offenesSet.value && !liste.some((g) => g.key === offenesSet.value)) offenesSet.value = '' })

onMounted(load)
</script>

<template>
  <h1 class="text-3xl font-semibold tracking-tight">Alle Karten</h1>
  <p class="mt-1 text-slate-500 dark:text-slate-400">Suche und Filter über alle Fächer.</p>
  <p v-if="error" class="mt-4 text-sm text-rose-600 dark:text-rose-400">{{ error }}</p>

  <section class="mt-6">
    <div class="mb-4 grid gap-2 sm:grid-cols-[1fr_auto_auto_auto_auto]" >
      <input v-model="q" class="input" placeholder="Karten durchsuchen" aria-label="Karten durchsuchen" />
      <select v-model="deckFilter" class="input sm:w-44" aria-label="Fach filtern">
        <option value="">Alle Fächer</option>
        <option v-for="d in decks" :key="d.id" :value="d.id">{{ d.name }}</option>
      </select>
      <select v-if="!gewaehltesFach" v-model="setFilter" class="input sm:w-44" aria-label="Set filtern">
        <option value="">Alle Sets</option>
        <option value="__ohne__">Ohne Set</option>
        <option v-for="s in setOptionen" :key="s" :value="s">Set: {{ s }}</option>
      </select>
      <select v-model="kindFilter" class="input sm:w-44" aria-label="Kartentyp filtern">
        <option value="">Alle Typen</option>
        <option v-for="(k, id) in KINDS" :key="id" :value="id">{{ k.label }}</option>
      </select>
      <label class="flex items-center gap-2 px-2 text-sm">
        <input v-model="onlyDue" type="checkbox" class="h-4 w-4 accent-teal-600" /> Nur fällige
      </label>
    </div>

    <SetLeiste v-if="gewaehltesFach" class="mb-3 block" :deck-id="gewaehltesFach.id" :sets="gewaehltesFach.sets || []" :alle="gewaehltesFach.card_count"
      :ohne="ohneSetImFach" v-model="setFilter" @changed="load" />

    <div v-if="gruppen.length" class="grid gap-3 md:grid-cols-2">
      <div v-for="g in gruppen" :key="g.key" class="md:col-span-2">
        <button type="button" class="panel flex w-full items-center justify-between gap-3 p-4 text-left transition hover:-translate-y-0.5"
                @click="setOeffnen(g.key)">
          <span>
            <span class="font-semibold">{{ g.setName || 'Ohne Set' }}</span>
            <span class="ml-2 text-sm text-slate-500 dark:text-slate-400">{{ deckName(g.deckId) }}</span>
          </span>
          <span class="flex items-center gap-3 text-sm text-slate-500 dark:text-slate-400">
            <span>{{ g.karten.length }} {{ g.karten.length === 1 ? 'Karte' : 'Karten' }}</span>
            <span v-if="g.faelligeAnzahl" class="rounded-full bg-primary/10 px-2 py-0.5 font-medium text-primary">{{ g.faelligeAnzahl }} fällig</span>
            <span class="text-base leading-none">{{ offenesSet === g.key ? '–' : '+' }}</span>
          </span>
        </button>

        <ul v-if="offenesSet === g.key" class="mt-2 grid gap-3 rounded-xl bg-backdrop p-3 md:grid-cols-2">
          <template v-for="c in g.karten" :key="c.id">
            <li v-if="bearbeitetId === c.id" class="md:col-span-2">
              <CardForm :deck-id="c.deck_id" :card="c" :sets="setsDesFachs(c.deck_id)" @saved="gespeichert" @cancel="bearbeitetId = null" />
            </li>
            <CardItem v-else :card="c" show-deck bearbeitbar @edit="bearbeitetId = c.id" @delete="remove(c)" />
          </template>
        </ul>
      </div>
    </div>
    <EmptyState v-else :title="cards.length ? 'Keine Karte passt zum Filter' : 'Noch keine Karten'"
      :text="cards.length ? 'Ändere die Suche oder die Filter.' : 'Öffne ein Fach, um die erste Karte anzulegen.'" />
  </section>
</template>
