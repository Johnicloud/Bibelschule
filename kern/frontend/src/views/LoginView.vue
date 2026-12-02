<script setup>
import { inject, onMounted, ref } from 'vue'
import { abmeldeHinweis, gemeinde, isAdmin, loggedIn, mussPasswortAendern, nachname, username as currentUsername, vorname } from '../state/auth'

const auth = inject('auth')
const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)
const code = ref('')
const codeNoetig = ref(false)   // Konto mit Zwei-Faktor-Anmeldung: nach richtigem Passwort den App-Code abfragen
const codeFeld = ref(null)
// Anmeldung über Authentik (Passkey oder Passwort + Code). Das Formular unten ist nur der Notzugang (NOTZUGANG=an).
const info = ref({ authentik: true, notzugang: false })
onMounted(async () => { try { info.value = await auth.info() } catch { /* Standard lassen */ } })
function mitAuthentik() { window.location.assign(auth.anmeldenUrl('/')) }

async function submit() {
  error.value = ''
  busy.value = true
  try {
    const res = await auth.login(username.value, password.value, codeNoetig.value ? code.value : null)
    currentUsername.value = res.username
    isAdmin.value = res.is_admin
    vorname.value = res.vorname || ''
    nachname.value = res.nachname || ''
    gemeinde.value = res.gemeinde || ''
    mussPasswortAendern.value = res.muss_passwort_aendern || false
    loggedIn.value = true
    abmeldeHinweis.value = ''
  } catch (e) {
    error.value = e.message
    if (e.zweiterFaktor) {
      if (!codeNoetig.value) error.value = ''
      codeNoetig.value = true
      code.value = ''
      setTimeout(() => codeFeld.value?.focus(), 0)
    }
  }
  finally { busy.value = false }
}
</script>

<template>
  <div class="mx-auto mt-24 max-w-sm px-4">
    <h1 class="text-2xl font-semibold tracking-tight">Anmelden</h1>
    <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">Bibelschule ist nur für eingeladene Konten.</p>
    <p v-if="abmeldeHinweis" class="panel mt-4 p-3 text-sm text-amber-700 dark:text-amber-300">{{ abmeldeHinweis }}</p>
    <div v-if="info.authentik" class="panel mt-6 grid gap-3 p-5">
      <button type="button" class="btn btn-primary" @click="mitAuthentik">Anmelden</button>
      <p class="text-sm text-slate-500 dark:text-slate-400">
        Mit Face ID bzw. Passkey oder Passwort und Code über login.lionsrv.cloud. Du bleibst angemeldet, solange du
        die Bibelschule mindestens alle 30 Tage benutzt (höchstens 90 Tage).
      </p>
    </div>
    <h2 v-if="info.authentik && info.notzugang" class="mt-8 text-sm font-medium text-slate-500 dark:text-slate-400">Notzugang</h2>
    <form v-if="info.notzugang || !info.authentik" class="panel mt-3 grid gap-3 p-5" @submit.prevent="submit">
      <input v-model="username" class="input" placeholder="Benutzername" aria-label="Benutzername" autocomplete="username" />
      <input v-model="password" type="password" class="input" placeholder="Passwort" aria-label="Passwort" autocomplete="current-password" />
      <template v-if="codeNoetig">
        <label class="mt-1 text-sm text-slate-500 dark:text-slate-400" for="code">
          Code aus deiner Authenticator-App (oder ein Notfall-Code)
        </label>
        <input id="code" ref="codeFeld" v-model="code" class="input text-center text-lg tracking-[0.3em] tabular-nums"
          inputmode="numeric" autocomplete="one-time-code" placeholder="123456" aria-label="Bestätigungscode" maxlength="9" />
      </template>
      <button class="btn btn-primary" :disabled="busy">{{ busy ? 'Melde an …' : 'Anmelden' }}</button>
      <p v-if="error" class="text-sm text-rose-600 dark:text-rose-400">{{ error }}</p>
    </form>
  </div>
</template>
