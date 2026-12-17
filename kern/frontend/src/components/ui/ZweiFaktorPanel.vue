<script setup>
// Konto-Seite, Abschnitt „Zwei-Faktor-Anmeldung“: Einrichten (QR-Code scannen, Code bestätigen, Notfall-Codes
// sichern) und Abschalten. Backend: /api/me/zwei-faktor/… (kern/backend, domain/totp.py).
import { inject, onMounted, ref } from 'vue'

const auth = inject('auth')
const aktiv = ref(false)
const uebrig = ref(0)
const einrichtung = ref(null)      // { geheimnis, adresse, qr_svg } während der Einrichtung
const code = ref('')
const notfallcodes = ref(null)     // nur direkt nach dem Einschalten sichtbar
const ausPasswort = ref('')
const ausCode = ref('')
const ausOffen = ref(false)
const fehler = ref('')
const busy = ref(false)

async function laden() {
  const me = await auth.me()
  aktiv.value = me.zwei_faktor
  uebrig.value = me.notfallcodes_uebrig || 0
}

async function schritt(fn) {
  fehler.value = ''
  busy.value = true
  try { await fn() } catch (e) { fehler.value = e.message } finally { busy.value = false }
}

const beginnen = () => schritt(async () => { einrichtung.value = await auth.zweiFaktorBeginnen(); code.value = '' })
const bestaetigen = () => schritt(async () => {
  notfallcodes.value = (await auth.zweiFaktorBestaetigen(code.value)).notfallcodes
  einrichtung.value = null
  await laden()
})
const abschalten = () => schritt(async () => {
  await auth.zweiFaktorAus(ausPasswort.value, ausCode.value)
  ausOffen.value = false
  ausPasswort.value = ausCode.value = ''
  notfallcodes.value = null
  await laden()
})
function kopieren() { navigator.clipboard?.writeText(notfallcodes.value.join('\n')) }

onMounted(() => laden().catch((e) => { fehler.value = e.message }))
</script>

<template>
  <section class="panel mt-6 p-5">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <h2 class="text-lg font-semibold">Zwei-Faktor-Anmeldung</h2>
      <span class="rounded-full px-2.5 py-0.5 text-xs font-medium"
        :class="aktiv ? 'bg-teal-100 text-teal-800 dark:bg-teal-500/15 dark:text-teal-300' : 'bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-300'">
        {{ aktiv ? 'Eingeschaltet' : 'Aus' }}
      </span>
    </div>

    <!-- Direkt nach dem Einschalten: Notfall-Codes einmal zeigen -->
    <div v-if="notfallcodes" class="mt-4 rounded-xl bg-amber-50 p-4 text-sm text-amber-900 dark:bg-amber-500/10 dark:text-amber-200">
      <p class="font-semibold">Zwei-Faktor-Anmeldung ist eingeschaltet. Bitte jetzt die Notfall-Codes sichern.</p>
      <p class="mt-1">Jeder Code gilt einmal, falls dein Handy weg ist. Sie werden nur jetzt angezeigt. Am besten in den Passwortmanager legen.</p>
      <ul class="mt-3 grid grid-cols-2 gap-1.5 font-mono text-base tabular-nums sm:grid-cols-4">
        <li v-for="c in notfallcodes" :key="c" class="select-all rounded bg-white/70 px-2 py-1 text-center dark:bg-black/20">{{ c }}</li>
      </ul>
      <div class="mt-3 flex flex-wrap gap-2">
        <button type="button" class="btn btn-outline" @click="kopieren">Kopieren</button>
        <button type="button" class="btn btn-primary" @click="notfallcodes = null">Ich habe sie gesichert</button>
      </div>
    </div>

    <template v-else-if="!aktiv && !einrichtung">
      <p class="mt-2 text-sm text-slate-500 dark:text-slate-400">
        Beim Anmelden fragt die Bibelschule dann zusätzlich nach einem 6-stelligen Code aus einer Authenticator-App
        (z. B. iPhone-Passwörter, Google Authenticator, Microsoft Authenticator, 2FAS).
      </p>
      <button type="button" class="btn btn-primary mt-4" :disabled="busy" @click="beginnen">Einrichten</button>
    </template>

    <div v-else-if="einrichtung" class="mt-4 grid gap-5 sm:grid-cols-[auto_1fr] sm:items-start">
      <div class="justify-self-center rounded-xl bg-white p-2 shadow-sm [&_svg]:h-52 [&_svg]:w-52" v-html="einrichtung.qr_svg" />
      <div class="grid gap-3 text-sm">
        <p><strong>1.</strong> QR-Code mit der Authenticator-App scannen. Auf dem Handy selbst geht auch:
          <a :href="einrichtung.adresse" class="text-primary underline">hier antippen</a>.</p>
        <p class="text-slate-500 dark:text-slate-400">Oder den Schlüssel von Hand eingeben:
          <code class="select-all break-all rounded bg-backdrop px-1.5 py-0.5">{{ einrichtung.geheimnis }}</code></p>
        <form class="grid gap-2" @submit.prevent="bestaetigen">
          <label for="zf-code"><strong>2.</strong> Den Code eingeben, den die App jetzt zeigt:</label>
          <div class="flex flex-wrap gap-2">
            <input id="zf-code" v-model="code" class="input w-40 text-center text-lg tracking-[0.3em] tabular-nums"
              inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="123456" />
            <button class="btn btn-primary" :disabled="busy || code.length < 6">Einschalten</button>
            <button type="button" class="btn btn-ghost" @click="einrichtung = null">Abbrechen</button>
          </div>
        </form>
      </div>
    </div>

    <template v-else>
      <p class="mt-2 text-sm text-slate-500 dark:text-slate-400">
        Beim Anmelden brauchst du deinen Code aus der App. Notfall-Codes übrig: <strong>{{ uebrig }}</strong>.
      </p>
      <button v-if="!ausOffen" type="button" class="btn btn-outline mt-4" @click="ausOffen = true">Abschalten …</button>
      <form v-else class="mt-4 grid gap-2 sm:max-w-sm" @submit.prevent="abschalten">
        <input v-model="ausPasswort" type="password" class="input" placeholder="Passwort" aria-label="Passwort" autocomplete="current-password" />
        <input v-model="ausCode" class="input" inputmode="numeric" autocomplete="one-time-code" placeholder="Code aus der App" aria-label="Code aus der App" />
        <div class="flex gap-2">
          <button class="btn btn-primary" :disabled="busy">Abschalten</button>
          <button type="button" class="btn btn-ghost" @click="ausOffen = false">Abbrechen</button>
        </div>
      </form>
    </template>

    <p v-if="fehler" class="mt-3 text-sm text-rose-600 dark:text-rose-400">{{ fehler }}</p>
  </section>
</template>
