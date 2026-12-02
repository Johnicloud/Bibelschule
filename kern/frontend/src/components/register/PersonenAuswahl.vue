<script setup>
// Gemeinsame Auswahl einer Person (oder eines Orts) aus dem Register: Suchfeld, die Liste filtert beim Tippen
// (Umlaute, Groß/Klein, ein Tippfehler, wie überall in den Listen). Gibt es den Namen nicht, kann man ihn
// direkt neu anlegen. Alle Stellen, die eine Person auswählen, nutzen nur diese Komponente (CLAUDE.md:
// Schnittstelle bei mehr als einem Zugriff). Die Liste kommt aus registerService.personenUndOrte().
import { computed, ref } from 'vue'
import { filtern, treffer, RANG } from '../../app-kern/export/listenFilter'
import TrefferText from '../../app-kern/export/TrefferText.vue'
import AppIcon from '../ui/AppIcon.vue'

const props = defineProps({
  eintraege: { type: Array, default: () => [] },     // [{ id, name }]
  ausschliessen: { type: Array, default: () => [] }, // IDs, die nicht angeboten werden (die Person selbst, schon gewählte)
  placeholder: { type: String, default: 'Person suchen …' },
  label: { type: String, default: 'Person suchen' },
  neuErlaubt: { type: Boolean, default: false },     // „„Name“ neu anlegen“ anbieten
  max: { type: Number, default: 8 },
  autofocus: { type: Boolean, default: false },
})
const emit = defineEmits(['gewaehlt', 'neu'])

const suche = ref('')
const offen = ref(false)
const feld = ref(null)
const angebot = computed(() => props.eintraege.filter((e) => !props.ausschliessen.includes(e.id)))
const treffer_ = computed(() => (suche.value.trim() ? filtern(angebot.value, suche.value) : angebot.value).slice(0, props.max))
const exakt = computed(() => props.eintraege.some((e) => treffer(e.name, suche.value, { unscharf: false })?.rang === RANG.exakt))
const neuZeigen = computed(() => props.neuErlaubt && suche.value.trim() && !exakt.value)

function waehlen(e) { emit('gewaehlt', e); suche.value = ''; offen.value = false }
function neu() { emit('neu', suche.value.trim()); suche.value = ''; offen.value = false }
function enter() {
  if (treffer_.value.length && suche.value.trim()) waehlen(treffer_.value[0])
  else if (neuZeigen.value) neu()
}
// Klick in die Liste kommt nach dem blur: kurz warten, sonst ist die Liste schon zu
function zu() { setTimeout(() => { offen.value = false }, 150) }
defineExpose({ fokus: () => feld.value?.focus() })
</script>

<template>
  <div class="min-w-0">
    <div class="relative">
      <AppIcon name="adressbuch" class="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 opacity-50" />
      <input ref="feld" v-model="suche" class="input !pl-8" type="search" :placeholder="placeholder" :aria-label="label"
        autocomplete="off" enterkeyhint="done" :autofocus="autofocus" @focus="offen = true" @input="offen = true" @blur="zu"
        @keydown.enter.prevent="enter" @keydown.esc.stop="offen = false" />
    </div>
    <ul v-if="offen && (treffer_.length || neuZeigen)" role="listbox" :aria-label="label"
      class="mt-1 max-h-64 overflow-y-auto rounded-xl border border-highlight bg-theme shadow-sm">
      <li v-for="e in treffer_" :key="e.id" role="option">
        <button type="button" class="block min-h-[40px] w-full break-words px-3 py-2 text-left hover:bg-backdrop"
          @mousedown.prevent @click="waehlen(e)">
          <TrefferText :text="e.name" :suche="suche" />
        </button>
      </li>
      <li v-if="neuZeigen" role="option">
        <button type="button" class="flex min-h-[40px] w-full items-center gap-1.5 break-words px-3 py-2 text-left text-teal-700 hover:bg-backdrop dark:text-teal-300"
          @mousedown.prevent @click="neu">
          <AppIcon name="plus" class="h-4 w-4 shrink-0" /> „{{ suche.trim() }}“ neu anlegen
        </button>
      </li>
    </ul>
    <p v-else-if="offen && suche.trim()" class="mt-1 text-xs opacity-60">Kein Treffer.</p>
  </div>
</template>
