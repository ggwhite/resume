// Builds chat/src/context.json: the resume as compact JSON in both languages, read from src/data/.
// The Worker puts it in the system prompt, so the chat can only answer from what the site already says.
// Run after any change in src/data/:  npm run context  (inside chat/)
import { writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '..')
// vite lives in the site's node_modules; it resolves the '@' alias and the photo import in shared.js
const { createServer } = await import(resolve(root, 'node_modules/vite/dist/node/index.js'))

const server = await createServer({
  configFile: false,
  root,
  logLevel: 'error',
  appType: 'custom',
  server: { middlewareMode: true, hmr: false, ws: false },
  optimizeDeps: { noDiscovery: true, include: [] },
  resolve: { alias: { '@': resolve(root, 'src') } },
})

// Only the record and the plain-language story layers; no page chrome, scene labels, flight copy or photo.
function pick(d) {
  const s = d.site
  const { photo, ...profile } = d.profile
  return {
    profile,
    about: d.about,
    summary: d.summary,
    competencies: d.competencies,
    aiWorkflow: d.aiWorkflow,
    experience: d.experience,
    project: d.project,
    education: d.education,
    site: {
      hero: { value: s.hero.value, chips: s.hero.chips, stack: s.hero.stack },
      bring: s.bring,
      work: { sub: s.work.sub, role: s.work.role, notes: s.work.notes, also: s.work.also },
      oss: { lines: s.oss.lines, flag: s.oss.flag, til: s.oss.til },
    },
  }
}

// The record fields keep industry wording (CLAUDE.md allows it in experience). The chat never sees it:
// phrases are rewritten with the neutral words (service, user, platform, grant / 服務、使用者、平台、發放),
// then the build fails if any banned word is left, so a new data line cannot slip one in.
const NEUTRAL = [
  ['players could claim rewards multiple times', 'users could claim a grant multiple times'],
  ['Reward Claim Bug', 'Grant Claim Bug'],
  [' (Gate/Lobby/Game)', ''],
  ['（Gate/Lobby/Game）', ''],
  ['real-time gaming platforms', 'real-time online platforms'],
  ['across gaming, payment', 'across online services, payment'],
  ['排查玩家重複領取活動獎勵', '排查使用者重複領取活動發放'],
  ['活動領獎', '活動領取'],
  [/\bplayers\b/g, 'users'], [/\bplayer\b/g, 'user'],
  [/\brewards\b/g, 'grants'], [/\breward\b/g, 'grant'],
  [/玩家/g, '使用者'], [/獎勵/g, '發放'],
]
const BANNED = /玩家|獎勵|博弈|Lobby|gaming|casino|player|reward|帶領|主導/gi

function neutralise(text) {
  for (const [from, to] of NEUTRAL) text = typeof from === 'string' ? text.split(from).join(to) : text.replace(from, to)
  const left = text.match(BANNED)
  if (left) {
    const where = [...text.matchAll(BANNED)].map((m) => '…' + text.slice(Math.max(0, m.index - 40), m.index + 30) + '…')
    throw new Error(`banned words left in context (add a NEUTRAL rule): ${[...new Set(left)].join(', ')}\n${where.join('\n')}`)
  }
  return text
}

try {
  const en = (await server.ssrLoadModule('/src/data/en.js')).default
  const zh = (await server.ssrLoadModule('/src/data/zh-tw.js')).default
  const context = { en: pick(en), 'zh-tw': pick(zh) }
  const text = neutralise(JSON.stringify(context))
  writeFileSync(resolve(here, 'src/context.json'), text + '\n')
  console.log(`context.json: ${text.length} chars, ~${Math.round(text.length / 4)} tokens (chars/4 estimate; CJK runs denser)`)
} finally {
  await server.close()
}
