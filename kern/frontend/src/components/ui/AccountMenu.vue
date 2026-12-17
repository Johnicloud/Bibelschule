<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { nachname, vorname } from '../../state/auth'
import ThemeSwitch from './ThemeSwitch.vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({ username: String })
const emit = defineEmits(['profile', 'logout'])

const open = ref(false)

function schliessen(e) {
  if (!e.target.closest('[data-account-menu]')) open.value = false
}
onMounted(() => document.addEventListener('click', schliessen))
onBeforeUnmount(() => document.removeEventListener('click', schliessen))

function go(fn) { open.value = false; fn() }

// Kürzel statt Personen-Symbol (z. B. „JM“), wie bei üblichen Konto-Knöpfen; Rückfall: erster Buchstabe des Benutzers.
const kuerzel = computed(() => {
  const k = `${vorname.value?.[0] || ''}${nachname.value?.[0] || ''}`
  return (k || props.username?.[0] || '?').toUpperCase()
})
const anzeigename = computed(() => [vorname.value, nachname.value].filter(Boolean).join(' ') || props.username)
</script>

<template>
  <div class="relative" data-account-menu>
    <button type="button"
      class="grid h-8 w-8 place-items-center rounded-full bg-primary-darker text-xs font-semibold tracking-wide text-white ring-2 ring-white/40 transition hover:ring-white/80"
      :aria-expanded="open" aria-haspopup="menu" :aria-label="`Konto: ${username}`" @click="open = !open">
      {{ kuerzel }}
    </button>

    <div v-if="open" role="menu" class="absolute right-0 mt-2 w-56 rounded-xl border border-highlight bg-theme py-1.5 text-theme-inv shadow-lg">
      <div class="px-3 py-1.5">
        <p class="truncate text-sm font-semibold">{{ anzeigename }}</p>
        <p v-if="anzeigename !== username" class="truncate text-xs opacity-60">{{ username }}</p>
      </div>
      <div class="flex w-full items-center justify-between px-3 py-2 text-sm">
        Dunkles Design
        <ThemeSwitch />
      </div>
      <button type="button" role="menuitem" class="flex w-full items-center gap-2 px-3 py-2 text-sm hover:bg-backdrop" @click="go(() => emit('profile'))">
        <AppIcon name="adressbuch" class="h-4 w-4 opacity-70" />
        Konto
      </button>
      <hr class="my-1.5 border-highlight" />
      <button type="button" role="menuitem" class="flex w-full items-center gap-2 px-3 py-2 text-sm text-error hover:bg-backdrop" @click="go(() => emit('logout'))">
        <AppIcon name="x" class="h-4 w-4" />
        Abmelden
      </button>
    </div>
  </div>
</template>
