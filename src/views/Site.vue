<template>
  <div class="site" :class="{ 'no-gl': !gl, 'is-zh': zh }" @pointermove="onGlow">
    <template v-if="!tour">
      <canvas ref="fieldEl" class="field" aria-hidden="true"></canvas>
      <div ref="labelEl" class="gl-labels" aria-hidden="true"></div>
    </template>
    <div class="progress" aria-hidden="true"><i ref="barEl"></i></div>

    <header class="nav" :class="{ scrolled }">
      <a class="nav-mark" href="#top" @click.prevent="go('top')">{{ profile.name }}</a>
      <nav v-if="!tour" class="nav-links" :aria-label="zh ? '區塊導覽' : 'Sections'">
        <a v-for="id in sectionIds" :key="id" :href="'#' + id" :class="{ on: active === id }" @click.prevent="go(id)">{{ s.nav[id] }}</a>
      </nav>
      <div class="nav-side">
        <div class="mode-switch" role="group" :aria-label="s.modes.label">
          <router-link :to="s.modes.resumeTo">{{ s.modes.resume }}</router-link>
          <router-link :to="s.modes.tourTo">{{ s.modes.tour }}</router-link>
        </div>
        <router-link class="nav-lang" :to="tour ? s.langSwitch.tourTo : s.langSwitch.to">{{ s.langSwitch.label }}</router-link>
        <a class="btn btn-solid" :href="data.pdf" target="_blank" rel="noopener">PDF</a>
      </div>
    </header>

    <!-- Tour mode: the camera flight over the toy harbor town; the résumé below is not rendered -->
    <template v-if="tour">
      <img v-if="!flightReady" class="flight-boot" :src="FLIGHT_BASE + 'overview.webp'" alt="" fetchpriority="high" aria-hidden="true" />
      <Flight :flight="s.flight" :profile="profile" :pdf="data.pdf" :download="data.labels.download" :resume-to="s.modes.resumeTo" @ready="flightReady = true" />
    </template>

    <main v-else id="top">
      <!-- Hero: who, what, proof, actions -->
      <section class="hero" data-stage-root data-scene="words">
        <div class="wrap hero-grid">
          <div class="hero-copy">
            <h1 class="name">
              <span class="sr">{{ s.hero.nameLines.join(' ') }}&nbsp;</span>
              <span v-for="(line, li) in nameChars" :key="li" class="name-line" :class="{ outline: li === 1 }" aria-hidden="true">
                <span v-for="(c, ci) in line" :key="ci" class="ch" :data-c="c" :style="{ '--i': li * 5 + ci }"></span>
              </span>
            </h1>
            <p class="hero-role"><strong>{{ profile.position }}</strong><span class="alt-name">{{ s.hero.altName }}</span><span class="stack">{{ s.hero.stack }}</span><span class="place">{{ profile.location }}</span></p>
            <p class="lede">{{ s.hero.value }}</p>
            <ul class="chips"><li v-for="c in s.hero.chips" :key="c">{{ c }}</li></ul>
            <div class="cta">
              <a class="btn btn-solid" :href="data.pdf" target="_blank" rel="noopener">{{ data.labels.download }} <span aria-hidden="true">↓</span></a>
              <a class="btn" :href="profile.github" target="_blank" rel="noopener">GitHub <span aria-hidden="true">↗</span></a>
              <a class="btn" href="#contact" @click.prevent="go('contact')">{{ s.hero.contact }}</a>
              <router-link class="btn" :to="s.modes.tourTo">{{ s.modes.heroTour }} <span aria-hidden="true">→</span></router-link>
            </div>
          </div>
          <div class="hero-side">
            <figure class="portrait" ref="portraitWrap" @pointermove="tilt" @pointerleave="untilt">
              <div class="portrait-card" :class="{ live: portraitLive }">
                <img :src="profile.photo" :alt="s.hero.photoAlt" width="560" height="700" />
                <canvas ref="portraitEl" aria-hidden="true"></canvas>
              </div>
            </figure>
            <div class="stage-slot hero-stage" aria-hidden="true"></div>
          </div>
        </div>
      </section>

      <!-- 01 · What I bring: three strengths, each proved by a story in two layers -->
      <section id="bring" class="sec">
        <div class="wrap">
          <header class="sec-head rv" data-scene="dust">
            <p class="idx">01</p>
            <h2 :aria-label="s.bring.title"><span v-for="(w, i) in split(s.bring.title)" :key="i" class="w" aria-hidden="true"><i :style="{ '--i': i }">{{ w }}</i></span></h2>
            <p class="sec-sub">{{ s.bring.sub }}</p>
          </header>
          <div v-for="(st, si) in s.bring.strengths" :key="si" class="strength">
            <p class="strength-line rv"><span class="strength-n">{{ si + 1 }}</span>{{ st.line }}</p>
            <article v-for="story in st.stories" :id="'story-' + story.scene" :key="story.scene" class="story" :class="{ 'story-flip': si === 2 }" data-stage-root :data-scene="story.scene">
              <div class="step">
                <h3>{{ story.head }}</h3>
                <p class="tldr">{{ story.tldr }}</p>
                <details class="deep">
                  <summary><span>{{ s.labels.detail }}</span><i aria-hidden="true"></i></summary>
                  <dl class="arc">
                    <div v-for="(d, di) in story.detail" :key="di" :class="'arc-' + d.k" :data-scene="d.scene || story.scene">
                      <dt>{{ s.labels[d.k] }}</dt>
                      <dd>{{ d.text }}</dd>
                    </div>
                  </dl>
                  <ul class="tags"><li v-for="t in story.tags" :key="t">{{ t }}</li></ul>
                </details>
              </div>
              <div class="stage-col"><div class="stage-slot" aria-hidden="true"></div></div>
            </article>
          </div>
        </div>
      </section>

      <!-- kinetic line -->
      <div ref="bandEl" class="band" aria-hidden="true" data-scene="dust">
        <p class="band-row"><span v-for="n in 4" :key="n">{{ s.quote }}</span></p>
        <p class="band-row alt"><span v-for="n in 4" :key="n">{{ s.quote }}</span></p>
      </div>

      <!-- 02 · Experience -->
      <section id="work" class="sec">
        <div class="wrap">
          <header class="sec-head rv" data-scene="dust">
            <p class="idx">02</p>
            <h2 :aria-label="s.work.title"><span v-for="(w, i) in split(s.work.title)" :key="i" class="w" aria-hidden="true"><i :style="{ '--i': i }">{{ w }}</i></span></h2>
            <p class="sec-sub">{{ s.work.sub }}</p>
          </header>
          <div class="story story-tl" data-stage-root data-scene="timeline">
            <div class="steps">
              <article class="job lead">
                <header class="job-head rv">
                  <p class="job-date">{{ tyche.start }} — {{ tyche.end }}</p>
                  <h3>{{ tyche.company }}</h3>
                  <p class="job-pos">{{ tyche.position }}</p>
                  <p class="job-role">{{ s.work.role }}</p>
                </header>
                <div v-for="n in s.work.notes" :key="n.scene" class="note rv" :data-scene="n.scene">
                  <h4>{{ n.head }}</h4>
                  <p>{{ n.text }}</p>
                </div>
                <div class="also rv" data-scene="timeline">
                  <h4 class="mini-head">{{ s.work.alsoTitle }}</h4>
                  <ul><li v-for="x in s.work.also" :key="x">{{ x }}</li></ul>
                  <details class="record">
                    <summary><span>{{ s.work.record }}</span><i aria-hidden="true"></i></summary>
                    <div class="tiles">
                      <section v-for="(items, title) in tyche.description" :key="title" class="tile glow">
                        <h4>{{ title }}</h4>
                        <ul v-if="Array.isArray(items)"><li v-for="it in items" :key="it">{{ it }}</li></ul>
                      </section>
                    </div>
                  </details>
                </div>
              </article>
              <h3 class="mini-head before rv">{{ s.work.earlier }}</h3>
              <component :is="g.fold ? 'details' : 'div'" v-for="g in earlier" :key="g.fold" :class="{ record: g.fold }">
                <summary v-if="g.fold"><span>{{ s.work.oldest }}</span><i aria-hidden="true"></i></summary>
                <article v-for="job in g.jobs" :key="job.id" class="job rv">
                  <header class="job-head">
                    <p class="job-date">{{ job.start }} — {{ job.end }}</p>
                    <h3>{{ job.company }}</h3>
                    <p class="job-pos">{{ job.position }}</p>
                  </header>
                  <div class="job-body">
                    <section v-for="(items, title) in job.description" :key="title">
                      <h4>{{ title }}</h4>
                      <ul v-if="Array.isArray(items)"><li v-for="it in items" :key="it">{{ it }}</li></ul>
                    </section>
                  </div>
                </article>
              </component>
            </div>
            <div class="stage-col"><div class="stage-slot" aria-hidden="true"></div></div>
          </div>
        </div>
      </section>

      <!-- 03 · Open source -->
      <section id="oss" class="sec" data-scene="dust">
        <div class="wrap">
          <header class="sec-head rv">
            <p class="idx">03</p>
            <h2 :aria-label="s.oss.title"><span v-for="(w, i) in split(s.oss.title)" :key="i" class="w" aria-hidden="true"><i :style="{ '--i': i }">{{ w }}</i></span></h2>
          </header>
          <article v-for="(p, i) in flagships" :key="p.id" class="xb rv" :class="'xb-' + p.id">
            <div class="xb-copy">
              <p class="xb-no" aria-hidden="true">0{{ i + 1 }}</p>
              <p class="repo-meta">
                <span>{{ p.repo.lang }}</span>
                <span v-if="p.repo.stars" class="star">★ {{ p.repo.stars }} {{ s.oss.stars }}</span>
                <span class="repo-date">{{ p.start }} — {{ p.end }}</span>
              </p>
              <h3><a :href="p.repo.url" target="_blank" rel="noopener">{{ p.title }}</a></h3>
              <p class="xb-line">{{ s.oss.lines[p.id] }}</p>
              <p class="xb-problem">{{ s.oss.flag[p.id].problem }}</p>
              <details class="deep xb-how">
                <summary><span>{{ s.oss.labels.how }}</span><i aria-hidden="true"></i></summary>
                <p>{{ s.oss.flag[p.id].how }}</p>
              </details>
              <ul class="xb-proof" :aria-label="s.oss.labels.proof"><li v-for="x in s.oss.flag[p.id].proof" :key="x">{{ x }}</li></ul>
              <a class="btn xb-btn" :href="p.repo.url" target="_blank" rel="noopener">{{ s.oss.labels.repo }} <span aria-hidden="true">↗</span></a>
            </div>
            <RepoDemo class="xb-stage" :kind="p.id" :t="s.oss.demo" />
          </article>

          <h3 class="mini-head rv more-head">{{ s.oss.labels.more }}</h3>
          <div class="repos">
            <article v-for="p in minorRepos" :key="p.id" class="repo glow rv">
              <p class="repo-meta">
                <span>{{ p.repo.lang }}</span>
                <span v-if="p.repo.archived" class="arch">{{ s.oss.archived }}</span>
                <span class="repo-date">{{ p.start }} — {{ p.end }}</span>
              </p>
              <h3><a :href="p.repo.url" target="_blank" rel="noopener">{{ p.title }}<span aria-hidden="true"> ↗</span></a></h3>
              <p class="repo-line">{{ s.oss.lines[p.id] }}</p>
              <RepoDemo :kind="p.id" :t="s.oss.demo" />
              <p v-for="d in p.description" :key="d" class="repo-desc">{{ d }}</p>
            </article>
            <a class="repo til glow rv" :href="s.oss.til.url" target="_blank" rel="noopener">
              <span class="til-mark" aria-hidden="true">TIL</span>
              <p class="repo-meta"><span>TIL</span></p>
              <h3>{{ s.oss.til.label }}<span aria-hidden="true"> ↗</span></h3>
              <p class="repo-line">{{ s.oss.til.line }}</p>
              <p class="til-url">ggwhite.github.io/ggwhite</p>
            </a>
          </div>
          <h3 class="mini-head rv">{{ s.oss.freelance }}</h3>
          <div class="ledger">
            <article v-for="p in gigs" :key="p.id" class="ledger-row rv">
              <p class="job-date">{{ p.start }} — {{ p.end }}</p>
              <h4>{{ p.name }}</h4>
              <ul><li v-for="d in p.description" :key="d">{{ d }}</li></ul>
            </article>
          </div>
        </div>
      </section>

      <!-- 05 · Toolbox -->
      <section id="skills" class="sec sec-skills">
        <div class="marquee" aria-hidden="true">
          <div class="marquee-track"><span v-for="(w, i) in marquee.concat(marquee)" :key="i">{{ w }}</span></div>
        </div>
        <div class="wrap">
          <header class="sec-head rv">
            <p class="idx">04</p>
            <h2 :aria-label="s.skills.title"><span v-for="(w, i) in split(s.skills.title)" :key="i" class="w" aria-hidden="true"><i :style="{ '--i': i }">{{ w }}</i></span></h2>
            <p class="sec-sub">{{ s.skills.hint }}</p>
          </header>
          <div class="kit rv">
            <div class="kit-langs" role="group" :aria-label="data.labels.programming">
              <button v-for="lang in langs" :key="lang" type="button" :aria-pressed="lang === lang0" :class="{ on: lang === lang0 }"
                @pointerenter="lang0 = lang" @focus="lang0 = lang" @click="lang0 = lang">{{ lang }}</button>
            </div>
            <div class="kit-libs" aria-live="polite">
              <p class="kit-big" aria-hidden="true">{{ lang0 }}</p>
              <ul :key="lang0"><li v-for="(l, i) in profile.programming[lang0]" :key="l" :style="{ '--i': i }">{{ l }}</li></ul>
            </div>
          </div>
          <dl class="tools rv">
            <div v-for="(list, group) in profile.tools" :key="group">
              <dt>{{ group }}</dt>
              <dd><span v-for="x in list" :key="x">{{ x }}</span></dd>
            </div>
          </dl>
          <div class="edu rv">
            <h3 class="mini-head">{{ data.labels.education }}</h3>
            <p v-for="e in data.education" :key="e.id"><b>{{ e.degree }}</b> — {{ e.school }} <span class="job-date">{{ e.start }} — {{ e.end }}</span></p>
          </div>
        </div>
      </section>

      <!-- 06 · Contact -->
      <section id="contact" class="sec contact" data-stage-root data-scene="handshake">
        <div class="wrap">
          <div class="stage-slot contact-stage" aria-hidden="true"></div>
          <p class="idx rv">05</p>
          <h2 class="rv">{{ s.contact.title }}</h2>
          <a class="mail rv" :href="'mailto:' + profile.email">{{ profile.email }}</a>
          <ul class="contact-list rv">
            <li>{{ profile.location }}</li>
            <li><a :href="profile.github" target="_blank" rel="noopener">github.com/ggwhite</a></li>
            <li><a :href="profile.linkedin" target="_blank" rel="noopener">linkedin.com/in/white-chang</a></li>
            <li><a :href="data.pdf" target="_blank" rel="noopener">{{ data.labels.download }}</a></li>
          </ul>
        </div>
        <footer class="foot">
          <span>{{ profile.name }} · {{ s.contact.sub }}</span>
          <a href="https://github.com/ggwhite/resume" target="_blank" rel="noopener">Vue · three.js · github.com/ggwhite/resume</a>
        </footer>
      </section>
    </main>
    <!-- "Ask my resume": only when the build sets VITE_CHAT_URL, and never in the tour -->
    <AskResume v-if="AskResume && !tour" :t="s.ask" :endpoint="CHAT_URL" />
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import en from '@/data/en'
import zhTw from '@/data/zh-tw'
import { repos } from '@/data/shared'
import RepoDemo from '@/components/RepoDemo.vue'
import { FLIGHT_BASE } from '@/flight/base'
// the tour's chunk (component + scrub engine) is only fetched on the tour routes
const Flight = defineAsyncComponent(() => import('@/components/Flight.vue'))
// the chat's chunk exists only when VITE_CHAT_URL is set at build time (the Worker URL, not a secret)
const CHAT_URL = import.meta.env.VITE_CHAT_URL || ''
const AskResume = CHAT_URL ? defineAsyncComponent(() => import('@/components/AskResume.vue')) : null
import '@/styles/site.css'

const props = defineProps({ locale: { type: String, default: 'en' }, mode: { type: String, default: 'resume' } })
const zh = computed(() => props.locale === 'zh-tw')
const tour = computed(() => props.mode === 'tour')
const flightReady = ref(false)
const data = computed(() => (zh.value ? zhTw : en))
const s = computed(() => data.value.site)
const profile = computed(() => data.value.profile)
const sectionIds = ['bring', 'work', 'oss', 'skills', 'contact']

const nameChars = computed(() => s.value.hero.nameLines.map((l) => Array.from(l)))
// headline → words (Latin) or characters (CJK) for the staggered reveal
const split = (t) => (/[一-鿿]/.test(t) ? Array.from(t) : t.split(' ').map((w, i, a) => (i < a.length - 1 ? w + ' ' : w)))
const tyche = computed(() => data.value.experience[0])
// jobs that started before 2016 are folded, so the page stays short; their text is still in the HTML
const earlier = computed(() => {
  const jobs = data.value.experience.slice(1), old = (j) => +j.start.match(/\d{4}/)[0] < 2016
  return [{ fold: false, jobs: jobs.filter((j) => !old(j)) }, { fold: true, jobs: jobs.filter(old) }]
})
const ossProjects = computed(() => data.value.project.filter((p) => repos[p.id]).map((p) => ({ ...p, title: p.name.split(' — ')[0], repo: repos[p.id] })))
const FLAGSHIPS = ['memory-mcp', 'jarvis', 'go-masker']
const flagships = computed(() => FLAGSHIPS.map((id) => ossProjects.value.find((p) => p.id === id)))
const minorRepos = computed(() => ossProjects.value.filter((p) => !FLAGSHIPS.includes(p.id)))
const gigs = computed(() => data.value.project.filter((p) => !repos[p.id]))
const langs = computed(() => Object.keys(profile.value.programming))
const lang0 = ref('Golang')
const marquee = computed(() => [
  ...langs.value.slice(0, 4), ...profile.value.tools['Data Store'].slice(0, 3), 'gRPC', 'RabbitMQ', 'Kafka',
  ...profile.value.tools['DevOps'].slice(0, 2), 'Skynet', 'Claude Code', 'MCP',
])
// timeline scene labels come straight from the experience record: start year · company id
const sceneTexts = computed(() => {
  const jobs = [...data.value.experience].reverse()
  const labels = Object.fromEntries(jobs.map((j, i) => ['j' + i, [`${j.start.match(/\d{4}/)[0]} · ${j.id}`]]))
  return { ...s.value.scenes, timeline: { labels, caps: [] } }
})

const fieldEl = ref(null), labelEl = ref(null), barEl = ref(null), portraitEl = ref(null), portraitWrap = ref(null), bandEl = ref(null)
const gl = ref(true), portraitLive = ref(false), scrolled = ref(false), active = ref('')
let reduced = false // read on mount: this component is also rendered on the server (scripts/prerender.mjs)
let field = null, disposePortrait = null, io = null, spy = null, stepIo = null, alive = true

function go(id) {
  if (tour.value) { window.scrollTo({ top: 0, behavior: reduced ? 'auto' : 'smooth' }); return }
  document.getElementById(id)?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
}
function onScroll() {
  const max = document.documentElement.scrollHeight - window.innerHeight
  scrolled.value = window.scrollY > 40
  if (barEl.value) barEl.value.style.transform = `scaleX(${max > 0 ? window.scrollY / max : 0})`
  const b = bandEl.value
  if (b && !reduced) { // the quote slides sideways as it crosses the viewport
    const r = b.getBoundingClientRect()
    if (r.bottom > 0 && r.top < window.innerHeight) b.style.setProperty('--p', ((window.innerHeight - r.top) / (window.innerHeight + r.height)).toFixed(4))
  }
}
function onGlow(e) {
  const el = e.target.closest?.('.glow')
  if (!el) return
  const r = el.getBoundingClientRect()
  el.style.setProperty('--mx', e.clientX - r.left + 'px')
  el.style.setProperty('--my', e.clientY - r.top + 'px')
}
function tilt(e) {
  if (reduced) return
  const r = portraitWrap.value.getBoundingClientRect()
  portraitWrap.value.style.setProperty('--rx', -((e.clientY - r.top) / r.height - 0.5) * 10 + 'deg')
  portraitWrap.value.style.setProperty('--ry', ((e.clientX - r.left) / r.width - 0.5) * 12 + 'deg')
}
function untilt() {
  portraitWrap.value.style.setProperty('--rx', '0deg')
  portraitWrap.value.style.setProperty('--ry', '0deg')
}
function hasWebGL() {
  try {
    const c = document.createElement('canvas')
    return !!(c.getContext('webgl2') || c.getContext('webgl'))
  } catch (e) { return false }
}

onMounted(async () => {
  reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  window.addEventListener('scroll', onScroll, { passive: true })
  onScroll()
  if (tour.value) return // the tour is only the flight: no sections to observe, no three.js

  io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue
      e.target.classList.add('in')
      io.unobserve(e.target)
    }
  }, { rootMargin: '0px 0px -8% 0px', threshold: 0.05 })
  document.querySelectorAll('.rv').forEach((el) => io.observe(el))

  spy = new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) active.value = e.target.id
  }, { rootMargin: '-45% 0px -45% 0px' })
  sectionIds.forEach((id) => spy.observe(document.getElementById(id)))

  // the step being read is lit; the rest dim (same reading line the WebGL stage uses)
  const wide = window.innerWidth >= 960
  stepIo = new IntersectionObserver((entries) => {
    for (const e of entries) e.target.classList.toggle('on', e.isIntersecting)
  }, { rootMargin: wide ? '-55% 0px -45% 0px' : '-72% 0px -28% 0px' })
  document.querySelectorAll('.step').forEach((el) => stepIo.observe(el))

  // three.js is loaded after first paint so the text never waits for it
  await nextTick()
  if (!hasWebGL()) { gl.value = false; return } // static CSS background instead; three.js is never downloaded
  try {
    const [{ createField }, { createPortrait }] = await Promise.all([import('@/gl/field'), import('@/gl/portrait')])
    if (!alive) return
    await document.fonts.load('800 100px "Bricolage Grotesque Variable"').catch(() => {}) // the hero words are sampled from this face
    if (!alive) return
    field = createField(fieldEl.value, { reduced, layer: labelEl.value, texts: sceneTexts.value, words: s.value.hero.words })
    gl.value = !!field
    if (field && !reduced) disposePortrait = createPortrait(portraitEl.value, profile.value.photo, () => { portraitLive.value = true })
    if (import.meta.env.DEV || location.search.includes('stats')) window.__field = field
  } catch (e) {
    if (import.meta.env.DEV) console.error(e)
    gl.value = false
  }
})

onBeforeUnmount(() => {
  alive = false
  window.removeEventListener('scroll', onScroll)
  io?.disconnect(); spy?.disconnect(); stepIo?.disconnect()
  field?.dispose(); disposePortrait?.()
})
</script>
