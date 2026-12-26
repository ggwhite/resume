// Server entry for scripts/prerender.mjs: renders one route to HTML and says what goes in its <head>.
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import App from './App.vue'
import router from './router'
import en from './data/en'
import zhTw from './data/zh-tw'

export const data = { en, 'zh-tw': zhTw }

export async function render(path) {
  await router.push(path)
  return renderToString(createSSRApp(App).use(router))
}
