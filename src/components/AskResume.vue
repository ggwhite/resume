<template>
  <div class="ask">
    <button v-show="!open" ref="launchEl" type="button" class="btn btn-solid ask-launch"
      aria-haspopup="dialog" :aria-expanded="open" aria-controls="ask-panel" @click="show">
      <span aria-hidden="true">✦</span> {{ t.open }}
    </button>

    <section v-if="open" id="ask-panel" ref="panelEl" class="ask-panel" role="dialog" aria-modal="false"
      aria-labelledby="ask-title" aria-describedby="ask-note">
      <header class="ask-head">
        <h2 id="ask-title" class="ask-title">{{ t.title }}</h2>
        <button type="button" class="ask-close" :aria-label="t.close" @click="close">×</button>
      </header>
      <p id="ask-note" class="ask-note">{{ t.note }}</p>

      <ol ref="logEl" class="ask-log" :class="{ 'is-empty': !log.length && !busy }" aria-live="polite" :aria-busy="busy">
        <li v-for="(m, i) in log" :key="i" class="ask-msg" :class="'ask-' + m.role">
          <span class="ask-who">{{ m.role === 'user' ? t.you : t.ai }}</span>
          <p>{{ m.content }}</p>
        </li>
        <li v-if="busy" class="ask-msg ask-assistant ask-busy">
          <span class="ask-who">{{ t.ai }}</span>
          <p>{{ t.thinking }}</p>
        </li>
      </ol>

      <p v-if="error" class="ask-error" role="alert">{{ error }}</p>

      <div v-if="!log.length" class="ask-suggest">
        <p class="ask-suggest-label" id="ask-suggest-label">{{ t.suggestLabel }}</p>
        <ul aria-labelledby="ask-suggest-label">
          <li v-for="q in t.suggestions" :key="q">
            <button type="button" class="ask-chip" :disabled="busy" @click="send(q)">{{ q }}</button>
          </li>
        </ul>
      </div>

      <form class="ask-form" @submit.prevent="send(draft)">
        <label class="ask-label" for="ask-input">{{ t.inputLabel }}</label>
        <input id="ask-input" ref="inputEl" v-model="draft" type="text" :maxlength="MAX" autocomplete="off"
          :placeholder="t.placeholder" aria-describedby="ask-limit" />
        <button type="submit" class="btn btn-solid ask-send" :disabled="busy || !draft.trim()">{{ t.send }}</button>
        <span id="ask-limit" class="ask-label">{{ t.tooLong }}</span>
      </form>
    </section>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

// t: site.ask strings for the current language; endpoint: the Worker URL (VITE_CHAT_URL)
const props = defineProps({ t: { type: Object, required: true }, endpoint: { type: String, required: true } })

const MAX = 500 // the Worker rejects longer questions
const TURNS = 6 // the Worker accepts at most 6 history turns (3 question/answer pairs, question first)
const ANSWER_MAX = 1200 // and answers in history up to 1200 characters

const open = ref(false), busy = ref(false), error = ref(''), draft = ref('')
const log = ref([]) // { role: 'user' | 'assistant', content }
const launchEl = ref(null), panelEl = ref(null), inputEl = ref(null), logEl = ref(null)

async function show() {
  open.value = true
  await nextTick()
  inputEl.value?.focus()
}
async function close() {
  if (!open.value) return
  open.value = false
  await nextTick()
  launchEl.value?.focus()
}

// Esc closes the panel wherever focus is on the page
const onKey = (e) => { if (e.key === 'Escape' && open.value) close() }
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

async function send(text) {
  const question = (text || '').trim().slice(0, MAX)
  if (!question || busy.value) return
  error.value = ''
  // the log is always question/answer pairs, so the last 6 turns start with a question
  const history = log.value.slice(-TURNS).map((m) => ({ role: m.role, content: m.role === 'assistant' ? m.content.slice(0, ANSWER_MAX) : m.content }))
  log.value.push({ role: 'user', content: question })
  draft.value = ''
  busy.value = true
  scrollLog()
  try {
    const res = await fetch(props.endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, history }),
      signal: AbortSignal.timeout(30000),
    })
    const body = await res.json().catch(() => ({}))
    if (!res.ok || typeof body.answer !== 'string') throw new Error('chat failed')
    log.value.push({ role: 'assistant', content: body.answer })
  } catch {
    log.value.pop() // drop the unanswered question so history stays user/assistant pairs
    draft.value = question // let the visitor send it again
    error.value = props.t.error
  } finally {
    busy.value = false
    scrollLog()
    await nextTick()
    inputEl.value?.focus()
  }
}

async function scrollLog() {
  await nextTick()
  if (logEl.value) logEl.value.scrollTop = logEl.value.scrollHeight
}
</script>
