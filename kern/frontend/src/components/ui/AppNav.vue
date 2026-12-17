<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({ active: String })
const emit = defineEmits(['nav'])

// Verwandte Reiter stehen jetzt in Gruppen zusammen (Klick öffnet eine kleine Auswahl darunter) statt als
// einzelne Symbole nebeneinander: „Fächer“ bündelt alles rund um ein Fach (Fächer/Noten/Adressbuch), „Schriften“
// alles Textbasierte (Bibel/Bibliothek/Skripte/Kommentare). Ein Eintrag ohne `gruppe` bleibt ein eigenes Symbol.
const items = [
  { id: 'subjects', label: 'Bibelschule', icon: 'diplom', gruppe: [
    { id: 'subjects', label: 'Fächer', icon: 'faecher' },
    { id: 'cards', label: 'Karten', icon: 'karten' },
    { id: 'noten', label: 'Noten', icon: 'noten' },
    { id: 'adressbuch', label: 'Adressbuch', icon: 'adressbuch' },
  ] },
  { id: 'schriften', label: 'Schriften', icon: 'buch', gruppe: [
    { id: 'bibel', label: 'Bibel', icon: 'buch' },
    { id: 'bibliothek', label: 'Bibliothek', icon: 'bibliothek' },
    { id: 'skripte', label: 'Skripte', icon: 'skripte' },
    { id: 'kommentare', label: 'Kommentare', icon: 'kommentare' },
  ] },
  // Seit 2026-11-16 auch die übrigen Werkzeuge in einer Gruppe: auf dem Handy waren 7 Symbole zu voll
  // (Wunsch Nutzer: „Leiste oben reduzieren“). So bleiben drei Knöpfe, die immer in die Kopfleiste passen.
  { id: 'werkzeuge', label: 'Werkzeuge', icon: 'baustein', gruppe: [
    { id: 'schnelllesen', label: 'Schnelllesen', icon: 'tempo' },
    { id: 'predigten', label: 'Predigten', icon: 'predigten' },
    { id: 'notizen', label: 'Notizen', icon: 'notizen' },
    { id: 'fragenki', label: 'Fragen und KI', icon: 'funken' },
    { id: 'glossar', label: 'Glossar', icon: 'glossar' },
  ] },
]

// Das Dropdown hängt per Teleport direkt an <body>, mit fester Position aus der tatsächlichen Knopf-Stelle
// (getBoundingClientRect beim Öffnen) – sonst würde es vom `overflow-x-auto` der Kopfzeile (nötig, damit die
// Navigation bei wenig Platz seitlich scrollt statt umzubrechen) oben abgeschnitten, weil dieselbe Eigenschaft
// auch nach oben/unten überlaufenden Inhalt kappt.
const offeneGruppe = ref(null)
const menuPos = ref({ top: 0, left: 0 })
const wurzel = ref(null)
const menuEl = ref(null)
function istAktiv(item) {
  return item.gruppe ? item.gruppe.some((k) => k.id === props.active) : item.id === props.active
}
function klick(item, event) {
  if (!item.gruppe) { emit('nav', item.id); return }
  if (offeneGruppe.value === item.id) { offeneGruppe.value = null; return }
  const rect = event.currentTarget.getBoundingClientRect()
  menuPos.value = { top: rect.bottom + 4, left: rect.left }
  offeneGruppe.value = item.id
}
function wahl(id) {
  offeneGruppe.value = null
  emit('nav', id)
}
const aussen = (e) => {
  if (wurzel.value && wurzel.value.contains(e.target)) return
  if (menuEl.value && menuEl.value.contains(e.target)) return
  offeneGruppe.value = null
}
const escape = (e) => { if (e.key === 'Escape') offeneGruppe.value = null }
onMounted(() => { document.addEventListener('click', aussen); document.addEventListener('keydown', escape) })
onBeforeUnmount(() => { document.removeEventListener('click', aussen); document.removeEventListener('keydown', escape) })
</script>

<template>
  <!-- Pillen-Leiste wie HaushaltsbuchNavigation der Finanzapp auf dem Desktop: eigene Leiste im Inhalt,
       aktiver Reiter mit farbigem Hintergrund (bg-primary), nicht Weiß – das war vorher kaum zu erkennen. -->
  <!-- Seit 2026-11-16: helle, durchscheinende Pille direkt auf der Kopfleiste statt dunklem Block; aktiver Knopf weiß
       mit Markenfarbe. Ab sm steht der Name neben dem Symbol. -->
  <nav ref="wurzel" class="flex flex-nowrap gap-0.5 rounded-xl bg-white/10 p-1" aria-label="Hauptnavigation">
    <button v-for="item in items" :key="item.id" :title="item.label" :aria-label="item.label"
      class="flex items-center justify-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm font-medium text-white/85 transition hover:bg-white/15 hover:text-white"
      :class="istAktiv(item) ? '!bg-white !text-primary shadow-sm' : ''"
      :aria-current="istAktiv(item) ? 'page' : undefined"
      :aria-expanded="item.gruppe ? offeneGruppe === item.id : undefined" @click="klick(item, $event)">
      <AppIcon :name="item.icon" class="h-5 w-5" />
      <span class="hidden md:inline">{{ item.label }}</span>
      <AppIcon v-if="item.gruppe" name="chevron" class="h-3 w-3 opacity-70" />
    </button>
  </nav>

  <Teleport to="body">
    <div v-if="offeneGruppe" ref="menuEl" role="menu"
      class="fixed z-50 min-w-[11rem] rounded-xl border border-highlight bg-theme p-1 shadow-lg"
      :style="{ top: menuPos.top + 'px', left: menuPos.left + 'px' }">
      <button v-for="k in items.find((i) => i.id === offeneGruppe)?.gruppe || []" :key="k.id" type="button" role="menuitem"
        class="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-theme-inv transition hover:bg-highlight"
        :class="k.id === active ? 'font-semibold text-primary' : ''" @click="wahl(k.id)">
        <AppIcon :name="k.icon" class="h-4 w-4 shrink-0" /> {{ k.label }}
      </button>
    </div>
  </Teleport>
</template>
