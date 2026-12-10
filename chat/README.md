# Ask my resume — chat Worker

A Cloudflare Worker behind the "Ask about my work" button on the resume site. A visitor's question goes
to Claude (`claude-haiku-5-5`, effort `low`, max 1024 output tokens) with the resume in the system prompt;
the answer comes only from `src/data/` (built into `src/context.json`).

- `src/chat.js` — validation, CORS, rate limit, mock mode, the Claude call, the system prompt
- `src/index.js` — Worker entry (default export only)
- `build-context.mjs` — writes `src/context.json` from `../src/data/en.js` and `../src/data/zh-tw.js`
- `test/` — vitest (`npm test`), no network

The API key lives only in a Wrangler secret named `ANTHROPIC_API_KEY`. It is never in this repo, in
`wrangler.toml`, in `.dev.vars`, or in the site bundle.

## Limits

- CORS allow-list: `ALLOWED_ORIGINS`. In `wrangler.toml` (production) it is only `https://ggwhite.github.io`.
  The localhost origins (`http://localhost:5173` dev, `http://localhost:4180` preview) are added in `.dev.vars`,
  which only `wrangler dev` reads. Other origins and requests without an `Origin` get 403.
- POST + `application/json` only. Body ≤ 16 KB: a larger `Content-Length` is rejected (413) before reading, and the
  read itself stops at 16 KB whatever the header says.
- Question ≤ 500 chars. `history` must be question/answer pairs (user first, strictly alternating), at most 6 turns;
  user turns ≤ 500 chars, assistant turns ≤ 1200 chars. Anything else is a 400, so a visitor cannot plant a fake
  assistant turn. The site sends answers cut to 1200 chars.
- 10 questions per minute per IP through the Workers Rate Limiting binding (`RATE_LIMITER`). Counts are approximate
  and per Cloudflare location. If the binding is missing, the Worker falls back to an in-memory per-isolate counter.
- About 300 answered questions per day for the whole Worker (`DAILY_CAP`), counted in Workers KV (`CHAT_KV`, free plan:
  1,000 writes/day). KV is eventually consistent and has no atomic increment, so a burst can slip a few past the cap,
  and a KV error lets the question through. Treat it as a soft cap: **the hard stop on cost is the monthly spend limit
  you set in the Anthropic Console.** Invalid requests do not count.
- No SDK retries (`maxRetries: 0`): a failed call is one billed attempt at most; the visitor can press Send again.

## Deploy (you run these)

Uses Wrangler 4.x, which needs Node ≥ 22.12 (`chat/.nvmrc` pins Node 22).

```bash
cd chat
nvm use 22
npm install

# 1. log in to Cloudflare (opens a browser)
npx wrangler login

# 2. store the API key as a secret (paste it at the prompt; it is not echoed)
#    Get a key at console.anthropic.com → API keys.
#    Also set a monthly spend limit in the Console, e.g. $5.
npx wrangler secret put ANTHROPIC_API_KEY

# 3. rebuild the resume context and deploy
npm run context         # writes src/context.json from ../src/data
npx wrangler deploy
# The first deploy also creates the CHAT_KV namespace (the binding has no id; Wrangler provisions it).
# Wrangler prints the Worker URL, e.g. https://resume-chat.<your-subdomain>.workers.dev
```

Then turn the button on in the site (the Worker URL is not a secret):

```bash
cd ..                                   # repo root
echo 'VITE_CHAT_URL=https://resume-chat.<your-subdomain>.workers.dev' > .env.production
npm run build                           # docs/ now includes the chat
git add .env.production docs && git commit -m "Turn on Ask my resume" && git push
```

To turn it off again: delete `.env.production` (or empty the value) and `npm run build`.

## After a resume change

`src/data/` changed → `npm run deploy` in `chat/` (it rebuilds `context.json` first). The site build alone does
not update what the chat knows.

`build-context.mjs` rewrites industry wording from the record fields into neutral words (service, user, platform,
grant / 服務、使用者、平台、發放) and fails if a banned word (玩家, 獎勵, 博弈, Lobby, gaming, casino, player, reward,
帶領, 主導) is still there. If it fails after a data change, add a rule to its `NEUTRAL` list. `npm test` checks
`context.json` for the same words.

## Local test (mock mode, no API call)

```bash
cd chat
nvm use 22
# local-only settings; never put a real key here
printf 'MOCK=1\nALLOWED_ORIGINS=https://ggwhite.github.io,http://localhost:5173,http://localhost:4180\n' > .dev.vars
npm test
npm run dev                             # http://127.0.0.1:8787
# in the repo root, another terminal:
VITE_CHAT_URL=http://127.0.0.1:8787/ npm run dev
```

With `MOCK=1` the Worker answers "Mock answer (no AI call): your question was N characters long."

## Cost

The system prompt (rules + both languages of the resume, ~10–16K tokens) is cached (`cache_control: ephemeral`,
5-minute TTL). At Haiku 5.5 prices ($0.10 in / $0.50 out per 1M; cache reads 0.1×, 5-minute cache writes 1.25×):
about $0.002 for a question that writes the cache and about $0.0003 for one that reads it.
