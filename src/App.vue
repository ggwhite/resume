<template>
  <router-view :key="$route.path" />
</template>

<script setup>
import { watchEffect } from 'vue'
import { useRoute } from 'vue-router'
import en from '@/data/en'
import zhTw from '@/data/zh-tw'

const route = useRoute()
watchEffect(() => {
  if (import.meta.env.SSR) return // scripts/prerender.mjs writes these into the page
  const root = document.documentElement
  root.classList.toggle('is-pdf', !!route.meta.pdf)
  const zh = route.path.includes('zh-tw')
  root.lang = zh ? 'zh-Hant-TW' : 'en'
  document.title = (zh ? zhTw : en).site.seo.title
})
</script>
