// Writes one static HTML page per public route into docs/, so crawlers that do not run JS get the
// whole resume. Runs at the end of `npm run build`, after the client build (docs/) and the server
// build of src/entry-server.js. The pages are hydrated by src/main.js.
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const { render, data } = await import(resolve(root, 'node_modules/.prerender/entry-server.mjs'))
const SITE = 'https://ggwhite.github.io/resume/'
const LANG = { en: { html: 'en', path: '', og: 'en_US' }, 'zh-tw': { html: 'zh-Hant-TW', path: 'zh-tw/', og: 'zh_TW' } }
// the tour retells the resume, so search engines are pointed at the resume page
const ROUTES = [
  { path: '', locale: 'en' },
  { path: 'zh-tw/', locale: 'zh-tw' },
  { path: 'tour/', locale: 'en' },
  { path: 'zh-tw/tour/', locale: 'zh-tw' },
]
const esc = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;')

function person(locale) {
  const d = data[locale], p = d.profile, url = SITE + LANG[locale].path
  return {
    '@context': 'https://schema.org',
    '@type': 'ProfilePage',
    url,
    inLanguage: LANG[locale].html,
    mainEntity: {
      '@type': 'Person',
      '@id': SITE + '#person',
      name: data.en.profile.name,
      alternateName: data['zh-tw'].site.hero.nameLines[0],
      url: SITE,
      jobTitle: p.position,
      description: d.site.seo.description,
      address: { '@type': 'PostalAddress', addressLocality: 'Taipei', addressCountry: 'TW' },
      worksFor: { '@type': 'Organization', name: d.experience[0].company },
      alumniOf: { '@type': 'CollegeOrUniversity', name: d.education[0].school },
      knowsAbout: [...Object.keys(p.programming), ...p.tools.DevOps, ...p.tools['Data Store']],
      sameAs: [p.github, p.linkedin],
    },
  }
}

function head(locale) {
  const { title, description } = data[locale].site.seo, url = SITE + LANG[locale].path
  const tags = [
    `<title>${esc(title)}</title>`,
    `<meta name="description" content="${esc(description)}">`,
    `<link rel="canonical" href="${url}">`,
    ...Object.values(LANG).map((l) => `<link rel="alternate" hreflang="${l.html}" href="${SITE + l.path}">`),
    `<link rel="alternate" hreflang="x-default" href="${SITE}">`,
    `<meta property="og:type" content="profile">`,
    `<meta property="og:url" content="${url}">`,
    `<meta property="og:title" content="${esc(title)}">`,
    `<meta property="og:description" content="${esc(description)}">`,
    `<meta property="og:locale" content="${LANG[locale].og}">`,
    `<meta property="og:image" content="${SITE}og.${locale}.png">`,
    `<meta property="og:image:width" content="1200">`,
    `<meta property="og:image:height" content="630">`,
    `<meta name="twitter:card" content="summary_large_image">`,
    `<script type="application/ld+json">${JSON.stringify(person(locale)).replace(/</g, '\\u003c')}</script>`,
  ]
  return tags.join('\n    ')
}

function swap(html, pattern, text) {
  if (!pattern.test(html)) throw new Error(`index.html: ${pattern} not found`)
  return html.replace(pattern, () => text)
}

const SEO = /<!--seo-->[\s\S]*<!--\/seo-->/
const shell = readFileSync(resolve(root, 'docs/index.html'), 'utf8')
for (const { path, locale } of ROUTES) {
  const body = await render('/' + path)
  let html = swap(shell, SEO, head(locale))
  html = swap(html, /<html lang="en">/, `<html lang="${LANG[locale].html}">`)
  html = swap(html, /<div id="app"><\/div>/, `<div id="app">${body}</div>`)
  const file = resolve(root, 'docs', path, 'index.html')
  mkdirSync(dirname(file), { recursive: true })
  writeFileSync(file, html)
  console.log(`docs/${path}index.html  ${(html.length / 1024).toFixed(0)} kB`)
}
// anything else (old /en and /legacy links, typos): the empty shell, and the router sends it home
writeFileSync(resolve(root, 'docs/404.html'), swap(shell, SEO, `<title>${esc(data.en.site.seo.title)}</title>\n    <meta name="robots" content="noindex">`))
rmSync(resolve(root, 'node_modules/.prerender'), { recursive: true })
