<template>
  <div class="flight" :style="ready ? null : { height: placeholderVh + 'vh' }">
    <router-link class="flight-skip" :to="resumeTo">{{ flight.skip }} <span aria-hidden="true">→</span></router-link>
    <div ref="host" @click="onStoryLink"></div>
  </div>
</template>

<script setup>
// Tour mode: scroll scrubs pre-rendered clips of a toy harbor town (see production/WORLD.md).
// The film carries no text; every word on it comes from `site.flight` in the data files.
// This component is loaded on the tour routes only, and the engine ships in the same chunk.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { mountScrollWorld } from '@/flight/scrub-engine.js'
import { FLIGHT_BASE } from '@/flight/base'

// viewport heights of scroll: the story stops in the middle carry three beats of copy each, so they
// get the most room; the hero and the pier hold one line
const EDGE_SCROLL = 1.0
const DIVE_SCROLL = 1.2
const CONN_SCROLL = 0.36
const PREFETCH = 0.9 // load a clip when it is this many screens away: only the first one at the top

const props = defineProps({
  flight: { type: Object, required: true },
  profile: { type: Object, required: true },
  pdf: { type: String, required: true },
  download: { type: String, required: true },
  resumeTo: { type: String, required: true },
})
const emit = defineEmits(['ready'])
const router = useRouter()

const host = ref(null), ready = ref(false)
const n = props.flight.stops.length
const scrollOf = (i) => (i === 0 || i === n - 1 ? EDGE_SCROLL : DIVE_SCROLL)
// same length the engine gives its scroll track (+1 screen so the last flight completes)
const screens = props.flight.stops.reduce((sum, _, i) => sum + scrollOf(i), 0) + (n - 1) * CONN_SCROLL + 1
const placeholderVh = Math.round(screens * 100)
let destroy = null

// "Read the full story": the classic resume of the same language, scrolled to that story (router.js)
const storyRoute = (id) => ({ path: props.resumeTo, query: { to: id } })
function onStoryLink(e) {
  const a = e.target.closest?.('a.sw-more')
  if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
  const st = props.flight.stops[[...host.value.querySelectorAll('.sw-copy')].indexOf(a.closest('.sw-copy'))]
  if (!st?.story) return
  e.preventDefault()
  router.push(storyRoute(st.story))
}

function config() {
  const p = props.profile
  const sections = props.flight.stops.map((st, i) => ({
    id: st.id, label: st.label, eyebrow: st.eyebrow, title: st.title, body: st.body, beats: st.beats, tags: st.tags,
    more: st.story ? { label: props.flight.fullStory, href: router.resolve(storyRoute(st.story)).href } : undefined,
    still: FLIGHT_BASE + st.id + '.webp',
    clip: FLIGHT_BASE + st.id + '.mp4',
    scroll: scrollOf(i),
    linger: i === 0 || i === n - 1 ? 0.5 : 0.35,
    cta: i === n - 1 ? {
      primary: { label: props.flight.readFull, href: router.resolve(props.resumeTo).href },
      secondary: { label: p.email, href: 'mailto:' + p.email },
      links: [
        { label: props.download, href: props.pdf, external: true },
        { label: 'GitHub', href: p.github, external: true },
        { label: 'LinkedIn', href: p.linkedin, external: true },
      ],
    } : undefined,
  }))
  return {
    nav: false,
    hint: props.flight.hint,
    diveScroll: DIVE_SCROLL,
    connScroll: CONN_SCROLL,
    prefetch: PREFETCH,
    sections,
    connectors: sections.slice(1).map((_, i) => FLIGHT_BASE + 'conn-' + (i + 1) + '.mp4'),
  }
}

onMounted(() => {
  destroy = mountScrollWorld(host.value, config())
  ready.value = true
  emit('ready')
})

onBeforeUnmount(() => destroy?.())
</script>
