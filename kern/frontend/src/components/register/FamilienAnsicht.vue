<script setup>
// Kleine Familienansicht um eine Person: Großeltern, Eltern, Person mit Ehepartnern, Geschwister, Kinder, Enkel.
// Daten aus registerService.familie() (nur die Standardarten). Namen springen zum Steckbrief.
defineProps({
  person: { type: Object, required: true },
  familie: { type: Object, required: true },
})
const emit = defineEmits(['oeffnen'])
</script>

<template>
  <div class="grid justify-items-center gap-1 rounded-xl bg-backdrop p-2 text-sm" aria-label="Familie">
    <template v-for="[schluessel, titel] in [['grosseltern', 'Großeltern'], ['eltern', 'Eltern']]" :key="schluessel">
      <template v-if="familie[schluessel].length">
        <p class="text-[11px] uppercase tracking-wide opacity-60">{{ titel }}</p>
        <div class="flex max-w-full flex-wrap justify-center gap-1.5">
          <button v-for="b in familie[schluessel]" :key="b.id" type="button" class="familie-name" @click="emit('oeffnen', b.andere)">{{ b.andere.name }}</button>
        </div>
        <span class="h-3 w-px bg-current opacity-30" aria-hidden="true" />
      </template>
    </template>

    <div class="flex max-w-full flex-wrap items-center justify-center gap-1.5">
      <span class="familie-name !border-primary font-semibold text-primary">{{ person.name }}</span>
      <template v-for="b in familie.partner" :key="b.id">
        <span class="opacity-60" title="verheiratet" aria-label="verheiratet mit">⚭</span>
        <button type="button" class="familie-name" @click="emit('oeffnen', b.andere)">{{ b.andere.name }}</button>
      </template>
    </div>
    <p v-if="familie.geschwister.length" class="flex max-w-full flex-wrap items-center justify-center gap-1.5 text-xs">
      <span class="opacity-60">Geschwister:</span>
      <button v-for="b in familie.geschwister" :key="b.id" type="button" class="familie-name !py-0.5 text-xs" @click="emit('oeffnen', b.andere)">{{ b.andere.name }}</button>
    </p>

    <template v-for="[schluessel, titel] in [['kinder', 'Kinder'], ['enkel', 'Enkel']]" :key="schluessel">
      <template v-if="familie[schluessel].length">
        <span class="h-3 w-px bg-current opacity-30" aria-hidden="true" />
        <p class="text-[11px] uppercase tracking-wide opacity-60">{{ titel }}</p>
        <div class="flex max-w-full flex-wrap justify-center gap-1.5">
          <button v-for="b in familie[schluessel]" :key="b.id" type="button" class="familie-name" @click="emit('oeffnen', b.andere)">{{ b.andere.name }}</button>
        </div>
      </template>
    </template>
  </div>
</template>

<style scoped>
.familie-name {
  @apply max-w-full break-words rounded-lg border border-highlight bg-theme px-2 py-1 hover:border-primary;
}
</style>
