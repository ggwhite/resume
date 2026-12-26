import { nextTick } from 'vue'
import { createMemoryHistory, createRouter, createWebHistory } from 'vue-router'
import Site from './views/Site.vue'

// printed by scripts/generate-pdf.py from the dev server; never part of the built site
const pdfRoutes = import.meta.env.DEV ? [
  { path: '/pdf', component: () => import('./views/ResumePdf.vue'), props: { locale: 'en' }, meta: { pdf: true } },
  { path: '/pdf/zh-tw', component: () => import('./views/ResumePdf.vue'), props: { locale: 'zh-tw' }, meta: { pdf: true } },
] : []

const router = createRouter({
  // real paths: each public route is prerendered to its own index.html (scripts/prerender.mjs)
  history: import.meta.env.SSR ? createMemoryHistory(import.meta.env.BASE_URL) : createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', component: Site, props: { locale: 'en' } },
    { path: '/en', redirect: '/' },
    { path: '/zh-tw/', component: Site, props: { locale: 'zh-tw' } },
    { path: '/tour/', component: Site, props: { locale: 'en', mode: 'tour' } },
    { path: '/zh-tw/tour/', component: Site, props: { locale: 'zh-tw', mode: 'tour' } },
    ...pdfRoutes,
    { path: '/legacy', redirect: '/' },
    { path: '/legacy/zh-tw', redirect: '/zh-tw/' },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
  scrollBehavior(to, from) {
    if (from.matched.length && to.path === from.path) return undefined
    if (to.hash) return { el: to.hash, top: 72 }
    // the tour's "Read the full story" links: open the résumé at that story (?to=<element id>),
    // once the fonts are in so the layout above it has settled; the nav bar stays clear of it
    const id = typeof to.query.to === 'string' ? to.query.to : ''
    if (!id) return { top: 0 }
    return document.fonts.ready.then(() => new Promise(requestAnimationFrame)).then(() => {
      const el = document.getElementById(id)
      return el ? { el, top: 88, behavior: 'instant' } : { top: 0 }
    })
  },
})

// Switching between the résumé and the tour crossfades with the View Transitions API when the
// browser has it and the visitor has not asked for reduced motion; otherwise it switches instantly.
const isTour = (r) => /\/tour\/?$/.test(r.path)
let finishTransition = null
router.beforeResolve((to, from) => {
  if (import.meta.env.SSR || !from.matched.length || isTour(to) === isTour(from)) return
  if (!document.startViewTransition || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  return new Promise((resolve) => {
    document.startViewTransition(() => new Promise((done) => { finishTransition = done; resolve() }))
  })
})
router.afterEach(() => {
  if (!finishTransition) return
  const done = finishTransition
  finishTransition = null
  nextTick(done) // the new view is in the DOM: let the browser capture it and crossfade
})

export default router
