<script setup lang="ts">
// Sources → a site's settings → Logins (design/password-manager.md): every
// login saved for the site, a row each — username, origin, last used, how many
// previous passwords; copy the username or the password on the row, the pencil
// opens it into the login editor, in place. A new one's site is typed,
// starting from the site's homepage. And the site's origins where saving a
// login is never offered, each to be offered again.
import { computed, ref, watch } from 'vue'
import Icon from './Icon.vue'
import Avatar from './Avatar.vue'
import LoginEditor from './LoginEditor.vue'
import { ago } from '../data'
import { askMaster, loginsOf, loginsState, neversOf, settled } from '../logins'

const props = defineProps<{ domain: string; homepage: string }>()

const shell = window.longbox?.logins
const list = ref<LoginSummary[]>([])
const nevers = ref<string[]>([])
const open = ref<string | null>(null) // a login's id, 'new', or none
const error = ref('')
const said = computed(() => (!loginsState.exists ? 'None yet: a master password comes first'
  : !loginsState.unlocked ? 'Locked: they open with the master password'
    : list.value.length ? `${list.value.length} saved, filled on click in the browser`
      : 'None saved yet: a sign-in in the browser offers to save it'))
const homeOrigin = computed(() => {
  try { return new URL(props.homepage || `https://${props.domain}/`).origin } catch { return `https://${props.domain}` }
})

async function load() {
  error.value = ''
  try {
    list.value = await loginsOf(props.domain)
    nevers.value = await neversOf(props.domain)
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  }
}
watch([() => loginsState.unlocked, () => props.domain], () => {
  open.value = null
  void load()
}, { immediate: true })

async function done() {
  open.value = null
  await load()
}
async function copy(l: LoginSummary, what: 'username' | 'password') {
  if (!shell) return
  await settled(what === 'password' ? shell.copy(l.id) : shell.copyName(l.username))
    .catch((e) => { error.value = e instanceof Error ? e.message : String(e) })
}
async function offerAgain(origin: string) {
  if (!shell) return
  await settled(shell.setNever(origin, false)).catch((e) => { error.value = String(e) })
  await load()
}
</script>

<template>
  <div class="card">
    <div class="srow">
      <div class="what"><b>Logins</b><span class="hint">{{ said }}</span></div>
      <button v-if="!loginsState.unlocked" class="btn" @click="askMaster"><Icon name="lock" :size="14" />
        {{ loginsState.exists ? 'Unlock…' : 'Set a master password…' }}</button>
      <button v-else-if="open !== 'new'" class="btn" @click="open = 'new'"><Icon name="plus" :size="14" />Add login</button>
    </div>
    <template v-if="loginsState.unlocked">
      <div v-if="open === 'new'" class="edited">
        <LoginEditor :login="null" :origin="homeOrigin" pick-origin @saved="done" @cancel="open = null" />
      </div>
      <template v-for="l in list" :key="l.id">
        <div class="srow">
          <Avatar :name="l.username || '?'" />
          <div class="what"><b>{{ l.username || '(no username)' }}</b>
            <span class="hint"><span class="mono">{{ l.origin }}</span> · {{ l.used ? `used ${ago(l.used)}` : 'not used yet' }}</span></div>
          <span v-if="l.previous.length" class="chip"><Icon name="clock" :size="12" />{{ l.previous.length }} previous</span>
          <div v-if="open !== l.id" class="lacts">
            <button v-if="l.username" class="iconbtn plain" title="Copy the username" @click="copy(l, 'username')"><Icon name="authors" :size="14" /></button>
            <button class="iconbtn plain" title="Copy the password — it leaves the clipboard after 30 seconds"
                    @click="copy(l, 'password')"><Icon name="key" :size="14" /></button>
            <button class="iconbtn plain" title="Edit" @click="open = l.id"><Icon name="edit" :size="14" /></button>
          </div>
        </div>
        <div v-if="open === l.id" class="edited">
          <LoginEditor :login="l" :origin="l.origin" @saved="done" @deleted="done" @cancel="open = null" />
        </div>
      </template>
      <div v-for="o in nevers" :key="o" class="srow">
        <div class="what"><b class="mono">{{ o }}</b><span class="hint">Saving a login is never offered here</span></div>
        <button class="btn" @click="offerAgain(o)">Offer again</button>
      </div>
    </template>
    <div v-if="error" class="err">{{ error }}</div>
  </div>
</template>

<style scoped>
.what > * { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.srow > .btn, .chip, .lacts { flex: none; }
.lacts { display: flex; }
.edited { border-top: 1px solid var(--line); }
.err { padding: 0 var(--sp-5) var(--sp-4); }
</style>
