import { createApp, createSSRApp } from 'vue'
import '@fontsource-variable/bricolage-grotesque'
import '@fontsource-variable/hanken-grotesk'
import '@fontsource-variable/jetbrains-mono'
import App from './App.vue'
import router from './router'

// Built pages arrive with their HTML (scripts/prerender.mjs) and are hydrated; the dev server and
// 404.html start from an empty #app.
const el = document.getElementById('app')
const app = (el.firstElementChild ? createSSRApp : createApp)(App).use(router)
router.isReady().then(() => app.mount(el))
