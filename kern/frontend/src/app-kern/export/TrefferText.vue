<script setup>
// Text mit hervorgehobenem Suchtreffer (gleiche Regeln wie listenFilter: Umlaute, Groß/Klein, ein Tippfehler).
import { computed } from 'vue'
import { stuecke } from './listenFilter'

const props = defineProps({ text: { type: [String, Number], default: '' }, suche: { type: String, default: '' } })
const teile = computed(() => stuecke(props.text, props.suche))
</script>

<template>
  <span><template v-for="(t, i) in teile" :key="i"><mark v-if="t.treffer"
    class="rounded-sm bg-amber-200/70 px-px text-inherit dark:bg-amber-400/30">{{ t.text }}</mark><template v-else>{{ t.text }}</template></template></span>
</template>
