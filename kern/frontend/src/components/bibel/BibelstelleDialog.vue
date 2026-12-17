<script setup>
// Bibelstelle (Register, Lexikon) direkt als Text lesen (Textbibel des Bibel-Dienstes, wie im Reiter „Bibel“):
// Kapitel mit hervorgehobenen Versen, ‹ › für Nachbarkapitel. Kein PDF-Laden; die PDF-Seite gibt es nur noch
// über den kleinen Zusatzlink unten. Am Handy als Blatt von unten, am Desktop als Fenster in der Mitte.
// Der gemeinsame Leser der App: geöffnet über useBibeltext().oeffneBibelstelle() (BibeltextHost in App.vue).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useBibeltext } from '../../composables/useBibeltext'

const props = defineProps({ text: { type: String, required: true } })
const emit = defineEmits(['schliessen'])
const bibeltext = useBibeltext()

const kapitel = ref(null)
const laedt = ref(true)
const fehler = ref('')
const pdfFehler = ref('')
const inhalt = ref(null)
const verseEl = new Map()

// „1Mo 12,1-3“ -> Verse 1 bis 3 hervorheben (der Dienst liefert `bereich`, sonst nur `markiert`)
const ursprung = ref(null) // { buch, kapitel, bereich } der nachgeschlagenen Stelle
function hervorgehoben(v) {
  const k = kapitel.value
  const u = ursprung.value
  if (!k || !u || k.buch !== u.buch || k.kapitel !== u.kapitel || !u.bereich) return false
  return v >= u.bereich.von && v <= u.bereich.bis
}

async function zumVers() {
  await nextTick()
  const k = kapitel.value
  const erster = k?.verse.find((v) => hervorgehoben(v.vers))
  const el = erster && verseEl.get(erster.vers)
  if (el) el.scrollIntoView({ block: 'center' })
  else inhalt.value?.scrollTo({ top: 0 })
}

async function laden() {
  laedt.value = true
  fehler.value = ''
  try {
    kapitel.value = await bibeltext.nachschlagen(props.text)
    const k = kapitel.value
    ursprung.value = { buch: k.buch, kapitel: k.kapitel,
      bereich: k.bereich || (k.markiert ? { von: k.markiert, bis: k.markiert } : null) }
    await zumVers()
  } catch (e) { fehler.value = e.message }
  finally { laedt.value = false }
}
async function blaettern(schritt) {
  const k = kapitel.value
  const ziel = k.kapitel + schritt
  if (ziel < 1 || ziel > k.kapitel_gesamt) return
  laedt.value = true
  try {
    const neu = await bibeltext.kapitel(k.buch, ziel)
    neu.markiert = null
    kapitel.value = neu
    await zumVers()
  } catch (e) { fehler.value = e.message }
  finally { laedt.value = false }
}
async function pdfOeffnen() {
  pdfFehler.value = ''
  const fenster = window.open('', '_blank') // sofort öffnen, sonst blockt Safari das Fenster nach dem await
  try {
    const url = await bibeltext.pdfSeiteUrl(props.text)
    if (fenster) fenster.location = url
    else window.open(url, '_blank')
  } catch (e) { fenster?.close(); pdfFehler.value = e.message }
}

function taste(ev) {
  if (ev.key === 'Escape') emit('schliessen')
  else if (ev.key === 'ArrowLeft') blaettern(-1)
  else if (ev.key === 'ArrowRight') blaettern(1)
}
watch(() => props.text, laden)
onMounted(() => { laden(); window.addEventListener('keydown', taste); document.body.style.overflow = 'hidden' })
onBeforeUnmount(() => { window.removeEventListener('keydown', taste); document.body.style.overflow = '' })
</script>

<template>
  <Teleport to="body">
    <div class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-6" @click.self="emit('schliessen')">
      <div role="dialog" aria-modal="true" :aria-label="`Bibelstelle ${text}`"
        class="flex max-h-[88vh] w-full flex-col overflow-hidden rounded-t-2xl border border-highlight bg-theme text-theme-inv shadow-xl sm:max-w-2xl sm:rounded-2xl">
        <header class="flex items-center gap-1 border-b border-highlight px-2 py-1.5">
          <button type="button" class="grid h-10 w-10 shrink-0 place-items-center rounded-lg text-xl disabled:opacity-30 hover:bg-backdrop"
            :disabled="!kapitel || kapitel.kapitel <= 1 || laedt" aria-label="Voriges Kapitel" @click="blaettern(-1)">‹</button>
          <div class="min-w-0 flex-1 text-center">
            <p class="truncate font-semibold">{{ kapitel ? `${kapitel.name} ${kapitel.kapitel}` : text }}</p>
            <p class="truncate text-xs opacity-60">{{ text }}</p>
          </div>
          <button type="button" class="grid h-10 w-10 shrink-0 place-items-center rounded-lg text-xl disabled:opacity-30 hover:bg-backdrop"
            :disabled="!kapitel || kapitel.kapitel >= kapitel.kapitel_gesamt || laedt" aria-label="Nächstes Kapitel" @click="blaettern(1)">›</button>
          <button type="button" class="grid h-10 w-10 shrink-0 place-items-center rounded-lg text-xl hover:bg-backdrop"
            aria-label="Schließen" @click="emit('schliessen')">×</button>
        </header>

        <div ref="inhalt" class="min-h-[30vh] flex-1 overflow-y-auto px-4 py-3 leading-relaxed">
          <p v-if="fehler" class="text-sm text-rose-600 dark:text-rose-400">{{ fehler }}</p>
          <p v-else-if="laedt && !kapitel" class="text-sm opacity-60">Lädt …</p>
          <p v-else-if="kapitel && !kapitel.verse.length" class="text-sm opacity-60">Für dieses Kapitel ist noch kein Text da.</p>
          <p v-else-if="kapitel" :class="laedt ? 'opacity-50' : ''">
            <template v-for="v in kapitel.verse" :key="v.id">
              <span v-if="v.ueberschrift || v.parallelstellen?.length" class="mb-1 mt-3 block first:mt-0">
                <span v-if="v.ueberschrift" class="block font-semibold italic">{{ v.ueberschrift }}</span>
                <span v-if="v.parallelstellen?.length" class="block text-xs opacity-70">
                  <template v-for="(p, i) in v.parallelstellen" :key="p">
                    <button type="button" class="underline decoration-dotted hover:text-primary" @click="bibeltext.oeffneBibelstelle(p)">{{ p }}</button><span v-if="i < v.parallelstellen.length - 1">; </span>
                  </template>
                </span>
              </span>
              <span :ref="(el) => (el ? verseEl.set(v.vers, el) : verseEl.delete(v.vers))"
                class="scroll-my-8" :class="hervorgehoben(v.vers) ? 'rounded bg-teal-100 px-1 py-0.5 ring-1 ring-teal-300 dark:bg-teal-500/20 dark:ring-teal-500/40' : ''">
                <sup class="mr-0.5 font-semibold text-primary">{{ v.vers }}</sup>{{ v.text }}{{ ' ' }}
              </span>
            </template>
          </p>
        </div>

        <footer class="flex items-center justify-between gap-2 border-t border-highlight px-4 py-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] text-xs">
          <span class="text-rose-600 dark:text-rose-400">{{ pdfFehler }}</span>
          <button type="button" class="shrink-0 text-slate-500 underline hover:text-primary dark:text-slate-400" @click="pdfOeffnen">
            PDF-Seite öffnen
          </button>
        </footer>
      </div>
    </div>
  </Teleport>
</template>
