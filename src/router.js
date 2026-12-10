import { nextTick } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import Site from './views/Site.vue'

const Pdf = () => import('./views/ResumePdf.vue')

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: Site, props: { locale: 'en' } },
    { path: '/en', redirect: '/' },
    { path: '/zh-tw', component: Site, props: { locale: 'zh-tw' } },
    { path: '/tour', component: Site, props: { locale: 'en', mode: 'tour' } },
    { path: '/zh-tw/tour', component: Site, props: { locale: 'zh-tw', mode: 'tour' } },
    { path: '/pdf', component: Pdf, props: { locale: 'en' }, meta: { pdf: true } },
    { path: '/pdf/zh-tw', component: Pdf, props: { locale: 'zh-tw' }, meta: { pdf: true } },
    { path: '/legacy', redirect: '/' },
    { path: '/legacy/zh-tw', redirect: '/zh-tw' },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
  scrollBehavior(to, from) {
    if (to.path === from.path) return undefined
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
const isTour = (r) => r.path.endsWith('/tour')
let finishTransition = null
router.beforeResolve((to, from) => {
  if (!from.matched.length || isTour(to) === isTour(from)) return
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
