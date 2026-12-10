# Resume scroll-world — plan (draft, 2026-12-09)

Goal: put a scroll-driven camera flight at the top of the resume site, the same technique as
Snacky Isle (`~/github/snacky-isle-site`). Scroll drives the time of a pre-rendered video.
The text stays real DOM text, and the PDF routes do not change.

## Decisions (user, 2026-12-09)

| Item | Choice |
|---|---|
| Production | Blender, one continuous take, like Snacky Isle (no AI video, no credits) |
| Art direction | Glossy toy: shiny plastic toy pieces, rounded edges, night, warm lights |
| Camera | Fly through the world: dive into each stop, rise, hop to the next |
| Mobile | Desktop only. Phones get the posters and the engine's light scrub |

How the seams work: the film is ONE Blender take. `encode.py` cuts it at the stop boundaries into
dives and connectors, so the seams are frame-identical by construction (Snacky: 35–42 dB).

## World: a toy harbor town at night

A small harbor town on the water, built from glossy toy pieces. Neutral images only: services,
users, platforms. NEVER gaming, casino or reward imagery (resume CLAUDE.md rule).

## Journey — 6 stops (approved 2026-12-09)

Each stop maps to a part of the site that already exists. The copy comes from `src/data/*.js`
(head / tldr), so it uses only confirmed facts.

| # | Stop | What is in the scene | Site section / story |
|---|---|---|---|
| 1 | The town from above | The whole harbor at night, lights on | hero: title + one-line value |
| 2 | The one-per-day gate | A turnstile where two toy figures reach the gate at once; a slow conveyor belt behind it | strength 1: race condition + slow query |
| 3 | The container port | A crane lifts 8 small toy buildings into shipping containers, one lit window at a time | strength 2: 8 platforms to Docker, no rollback |
| 4 | The workshop | One toy robot builds a part; a second robot at an inspection desk checks it | strength 3: one agent writes, another checks |
| 5 | The lighthouse and the archive | A lighthouse that watches the town (Jarvis); an archive of drawers (memory-mcp) | GitHub: open source projects |
| 6 | The pier at dawn | A road of signposts (past jobs) that ends at a pier with a boat | experience + contact |

Security stories (tamper / inject): a guard tower at the container port (stop 3). Approved 2026-12-09.

## Page layout

- Top: the flight (6 stops). Each stop pins a short copy block: eyebrow, title, one line.
- Below: the current page stays (the stories with their engineering-detail layer, experience,
  GitHub demos, contact), and the three.js stage stays too (user, 2026-12-09).
- Text loads first and never waits for the video. Clips load lazily as Blobs.
- `prefers-reduced-motion`: show the stills only.
- Resume CLAUDE.md needs one new rule: the flight is a metaphor layer; facts stay in the copy.

## Build steps

| Step | Output | Check |
|---|---|---|
| 1. Look spike | `production/blender/world.py` with one test scene + 1 lookdev still at 50% | user approves the glossy-toy look |
| 2. Build the 6 stops | toy pieces for each stop (materials via Snacky's `nodekit.py`) | lookdev still per stop, user approves |
| 3. Camera path | `CAM_KEYS` + `STOPS` | low-res preview film, user approves pacing |
| 4. Render | `production/renders/desk/#####.png`, 1280x720 | full frame count, no gaps |
| 5. Encode + seams | `public/flight/*.mp4` (crf 24, `-g 8`, no audio) + posters `*.webp` | `seams.py`: every seam ≥ 35 dB |
| 6. Page | `scrub-engine.js` mounted in a Vue component; copy in `en.js` / `zh-tw.js` | Playwright screenshots at each seam; no console errors |
| 7. Regression | — | `npm run build` passes; `npm run pdf` passes (1 page each, text check) |

Reuse from Snacky: `nodekit.py`, `render_flight.sh` / `locked.sh`, `encode.py`, `seams.py`,
`assets/js/scrub-engine.js`.

Git: render frames and Blender caches go in `.gitignore`; only the encoded clips and posters are committed.

## Review mode (user, 2026-12-10)

The user wants to see the finished result, not each batch. Build steps 2–6 run without user
checkpoints; Claude reviews each batch itself. Stop 6 default: the sky slowly turns to dawn at the
last stop. Nothing is committed, pushed or deployed until the user has seen the local preview.

## Two modes (user, 2026-12-10)

Both versions stay on the site. Claude chose the switch: URL-based modes, classic résumé by default
(`/#/`, `/#/zh-tw`), the flight only on `/#/tour` and `/#/zh-tw/tour`. A "Résumé | Tour" segmented
switch sits in the nav; the classic hero links to the tour; the tour links back. Flight shortened to ~8 screens.
