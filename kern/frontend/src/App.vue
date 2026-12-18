<script setup>
import { computed, defineAsyncComponent, inject, onMounted, ref, watch } from 'vue'
import AppHeader from './components/ui/AppHeader.vue'
import StudyFab from './components/ui/StudyFab.vue'
import BibeltextHost from './components/bibel/BibeltextHost.vue'
import HomeView from './views/HomeView.vue'
import SubjectsView from './views/SubjectsView.vue'
import LoginView from './views/LoginView.vue'
import PasswortAendernPflichtView from './views/PasswortAendernPflichtView.vue'
import { abmeldeHinweis, authentik, gemeinde, isAdmin, kontoUrl, loggedIn, mussPasswortAendern, nachname, username, vorname } from './state/auth'

// Ladezeit (2026-12-01): Start, Fächerliste und Anmeldung sind sofort im ersten Paket. Alle anderen Ansichten
// kommen als eigene Teile (Code-Splitting) und werden nach der Anmeldung im Leerlauf vorgeladen, damit ein
// Wechsel trotzdem ohne Wartezeit geht.
const LADER = {
  SubjectView: () => import('./views/SubjectView.vue'),
  CardsView: () => import('./views/CardsView.vue'),
  StudyView: () => import('./views/StudyView.vue'),
  ProfileView: () => import('./views/ProfileView.vue'),
  AdressbuchView: () => import('./views/AdressbuchView.vue'),
  NotenView: () => import('./views/NotenView.vue'),
  BibelView: () => import('./views/BibelView.vue'),
  BibliothekView: () => import('./views/BibliothekView.vue'),
  SkripteView: () => import('./views/SkripteView.vue'),
  SchnelllesenView: () => import('./views/SchnelllesenView.vue'),
  PredigtenView: () => import('./views/PredigtenView.vue'),
  NotizenView: () => import('./views/NotizenView.vue'),
  FragenKiView: () => import('./views/FragenKiView.vue'),
  GlossarView: () => import('./views/GlossarView.vue'),
  KommentareView: () => import('./views/KommentareView.vue'),
}
const { SubjectView, CardsView, StudyView, ProfileView, AdressbuchView, NotenView, BibelView, BibliothekView, SkripteView, SchnelllesenView, PredigtenView, NotizenView, FragenKiView, GlossarView, KommentareView } = Object.fromEntries(
  Object.entries(LADER).map(([name, lader]) => [name, defineAsyncComponent(lader)]))
function alleAnsichtenVorladen() {
  const leerlauf = window.requestIdleCallback || ((fn) => setTimeout(fn, 300))
  leerlauf(() => Object.values(LADER).forEach((lader) => lader().catch(() => {})))
}
watch(loggedIn, (drin) => { if (drin) alleAnsichtenVorladen() })

// Kein Leerlauf-Abmelden mehr (Wunsch Nutzer 2026-12-02): Die Sitzung gilt 30 Tage gleitend, höchstens 90 Tage
// (Server: sqlite_session_store.py). Abgelaufen merkt die Oberfläche über 401 (http.js).

const auth = inject('auth')
const view = ref('home') // 'home' | 'subjects' | 'subject' | 'cards' | 'study' | 'profile' | 'adressbuch' | 'noten' | 'bibel' | 'bibliothek' | 'schnelllesen' | 'predigten' | 'notizen' | 'fragenki' | 'glossar' | 'kommentare'
const subjectId = ref(null) // aktuelles Fach (Fach-Ansicht oder Lernen eines Fachs)
const tab = ref('uebersicht') // Reiter im Fach = Name des Dienstes (oder 'aufgaben'/'uebersicht')

function go(next, id = null, nextTab = null) {
  view.value = next
  subjectId.value = id
  if (nextTab) tab.value = nextTab
}
function nav(id) { go(id) } // Lernen über die Navigation = alle fälligen Karten
async function logout() { await auth.logout().catch(() => {}); loggedIn.value = false }
const active = computed(() => (view.value === 'subject' ? 'subjects' : view.value))

// Rücksprung von Authentik: ?anmeldefehler=… (Anmeldung abgelehnt) oder ?bestaetigt=1 (heikle Aktion bestätigt).
// Die Ansicht wird gemerkt, damit man nach der Bestätigung dort weitermacht, wo man war.
const bestaetigtHinweis = ref(false)
const ANSICHT = 'bibelschule-ansicht'
watch([view, subjectId, tab], () => sessionStorage.setItem(ANSICHT, JSON.stringify([view.value, subjectId.value, tab.value])))
function ruecksprungAuswerten() {
  const q = new URLSearchParams(window.location.search)
  if (q.has('anmeldefehler')) abmeldeHinweis.value = q.get('anmeldefehler')
  if (q.has('bestaetigt') && sessionStorage.getItem('bestaetigung')) {
    sessionStorage.removeItem('bestaetigung')
    try { const [v, id, t] = JSON.parse(sessionStorage.getItem(ANSICHT) || 'null'); if (v) go(v, id, t) } catch { /* egal */ }
    bestaetigtHinweis.value = true
    setTimeout(() => { bestaetigtHinweis.value = false }, 8000)
  }
  if (q.has('anmeldefehler') || q.has('bestaetigt')) window.history.replaceState(null, '', window.location.pathname)
}

onMounted(async () => {
  ruecksprungAuswerten()
  try {
    const me = await auth.me()
    authentik.value = Boolean(me.authentik)
    kontoUrl.value = me.konto_url || ''
    username.value = me.username
    isAdmin.value = me.is_admin
    vorname.value = me.vorname || ''
    nachname.value = me.nachname || ''
    gemeinde.value = me.gemeinde || ''
    mussPasswortAendern.value = me.muss_passwort_aendern || false
    loggedIn.value = true
  } catch { loggedIn.value = false }
})
</script>

<template>
  <LoginView v-if="loggedIn === false" />
  <PasswortAendernPflichtView v-else-if="loggedIn && mussPasswortAendern" @erledigt="mussPasswortAendern = false" @logout="logout" />
  <template v-else-if="loggedIn">
    <AppHeader :username="username" :zurueck="view === 'subject'" :active="active" @nav="nav" @logout="logout" @profile="go('profile')" @back="go('subjects')" />
    <main class="mx-auto max-w-5xl px-4 pb-24 pt-6">
      <p v-if="bestaetigtHinweis" role="status" class="panel mb-4 p-3 text-sm text-teal-700 dark:text-teal-400">
        Bestätigt. Bitte die Aktion jetzt noch einmal antippen.
      </p>
      <HomeView v-if="view === 'home'" @open-subject="(id, t) => go('subject', id, t)" @study="go('study')" @nav="nav" />
      <SubjectsView v-else-if="view === 'subjects'" @open-subject="(id) => go('subject', id, 'uebersicht')" />
      <SubjectView v-else-if="view === 'subject'" :key="subjectId" :subject-id="subjectId" v-model:tab="tab"
        @study="go('study', subjectId)" />
      <CardsView v-else-if="view === 'cards'" />
      <ProfileView v-else-if="view === 'profile'" @back="go('home')" />
      <AdressbuchView v-else-if="view === 'adressbuch'" />
      <NotenView v-else-if="view === 'noten'" />
      <BibelView v-else-if="view === 'bibel'" />
      <BibliothekView v-else-if="view === 'bibliothek'" />
      <SkripteView v-else-if="view === 'skripte'" />
      <SchnelllesenView v-else-if="view === 'schnelllesen'" />
      <PredigtenView v-else-if="view === 'predigten'" />

      <NotizenView v-else-if="view === 'notizen'" />
      <FragenKiView v-else-if="view === 'fragenki'" />
      <GlossarView v-else-if="view === 'glossar'" />
      <KommentareView v-else-if="view === 'kommentare'" />
      <StudyView v-else :deck-id="subjectId" @back="subjectId ? go('subject', subjectId) : go('home')" />
    </main>
    <StudyFab @study="go('study')" />
    <BibeltextHost />
  </template>
</template>
