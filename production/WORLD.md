# Resume scroll-world — world (step 2)

One world, not separate dioramas. `production/blender/world.py` builds it all in every render:
`build_world()` (land, road, filler) + every stop in `STOPS`; `--stop <name>` only picks the camera framing.
`--stop map` renders the whole world from above (`production/lookdev/v5/layout-map.png`); all 6 stops are built.

## World layout

The stops sit in a clockwise arc around a bay that opens to the south (-y), in flight order.
Units are Blender metres; z = 0 is the water. Land top is `LAND_TOP = 0.55`; the port quay top is `QUAY_TOP = 0.7`.

| # | Stop | Origin constant | Origin (x, y) | Where | Built in |
|---|---|---|---|---|---|
| 1 | Town overview | `OVERVIEW` | (-44, -10) | town centre on the west arm: round fountain square, ring of 8 houses (open to the north for the road), lamps, trees. Its framing is the hero shot of the whole town (`HERO`) | batch 3 (`build_overview`) |
| 2 | One-per-day gate | `GATE` | (-24, 15) | inland, north-west of the bay, round plaza on the road | batch 1 (`build_gate`) |
| 3 | Container port | `PORT` | (0, 0) | north shore, quay faces the bay (-y); unchanged from v2 | spike (`build_port`) |
| 4 | Workshop | `WORKSHOP` | (24, 15) | inland, north-east of the bay, open front faces -y | batch 1 (`build_workshop`) |
| 5 | Lighthouse + archive | `LIGHTHOUSE`, `ARCHIVE` | (33, -7), (34.6, 1.2) | lighthouse on the east headland (land juts west to x≈31); the archive sits north of it, open front facing east onto the road | batch 2 (`build_lighthouse`) |
| 6 | Pier | `PIER` | (37, -28) | east shore; the wooden pier runs west (-x) into the bay to x≈26.5, boat moored on its south side; six plain signposts line the road from (40, -12) down to the pier | batch 2 (`build_pier`, also `--light dawn`) |

Neighbour distances (flight order): 1→2 ≈ 32, 2→3 ≈ 28, 3→4 ≈ 28, 4→5 ≈ 24, 5→6 ≈ 21.

- **Land** (`LAND` polygon, `slab_poly`): one horseshoe slab, 1.4 thick, rounded rim. Since batch 3 the
  outline is `LAND_INNER` (bay shore, port notch, lighthouse headland, pier shore: fixed) + `chaikin(LAND_OUTER)`
  (a bumpy outer coast, rounded). Keep the outer coast at least ~8 units from the road so the seeded filler
  does not move. West arm x -60..-36,
  north band y up to 44, east arm x 36..62 (with the lighthouse headland). A notch x -12..12, y < 6.8 keeps
  water on both sides of the port quay, so the port still reads like the v2 still.
- **Bay**: open water south of the north shore (y ≈ -2..1) between the arms (x -36..36).
- **Road** (`ROAD` polyline): one grey road linking 1 → 2 → (behind the port, y ≈ 10) → 4 → 5 → 6.
  Stops sit on it, so the camera path can follow it.
- **Ground** (batch 2): matte toy grass (`grass_mat`, noise-varied greens), a sandy shore band 0.9 wide
  just below the land top (`offset_poly(LAND, 0.9)`), two rounded hills (`HILLS`: (-52, 25) and (50, 29)).
- **Filler** (batch 2, seeded `random.Random(7)` so it never moves between renders): walking the road, a lamp
  post every 6 units (alternating sides, 1.2 off the centre line), houses and tree clusters 3.4–5.6 off the road,
  low hedge rows 1.45 off the road with gaps. Nothing is placed inside `EXCLUDE` (circles around every stop and
  the signpost stretch) or on the hills. Far corners keep only a few trees.
- The beam of the lighthouse points north-west over the town; it is a static soft cone for now (the sweep can be
  animated in the camera-path step).
- **Extra filler** (camera-path step, `build_hamlets`, its own seed `random.Random(23)`, placed after the road
  filler so that one does not move): 22 hamlets (a ring of 3-5 toy houses with lit windows around a lamp post, 2-3
  groups of round trees around each) and loose groups of round trees in the green that is still empty: 87 houses,
  22 lamps, 242 trees. Kept out of `EXCLUDE`, the hills, 2.6+ off the road, and 6+ off every stop camera's sight line
  (`STOP_SIGHTLINES`, cam xy -> target xy), so the approved stop stills keep their foreground.
  Road filler (unchanged): lamps 10, houses 12, trees 20, hedge rows 38.
- **Hero camera** (stop 1, `HERO`, since v6): cam (20, -54, 38) -> target (14, 0, 0), lens 27, `shift_x` -0.14:
  a lower 3/4 view (35 degrees down) from over the bay mouth looking north. Lighthouse near, port and workshop in the
  middle, the gate further back (frame x: gate 0.31, port 0.48, workshop 0.75, lighthouse 0.87); the pier sits just
  below the bottom-right edge and the town centre (stop 1's square) just off the left edge. The bay water fills the
  calm left third for the page title. Replaces the v5 top-down map view (cam (4, -164, 213), lens 50).
- **Map camera** (`MAP_FRAME`): cam (0, -78, 118) → target (0, 2, 0), lens 34, no depth of field.

Rules for later batches: build new stops at their origin constant, keep inside the land outline (or on the
water edge for 5 and 6), and register the build function in `STOPS`. Do not move existing origins; if a
stop needs more room, edit `LAND` and update this file.

## Camera path

One continuous take, 24 fps, `FILM_LENGTH` = 45 s, 1081 frames (frame f shows t = (f-1)/24). `FLIGHT_STOPS` in
`world.py` holds the stop windows; `encode.py` will cut the take there.

| Stop | Start s | End s | Start frame | End frame |
|---|---|---|---|---|
| overview (hero) | 0.0 | 5.0 | 1 | 121 |
| gate | 9.0 | 13.5 | 217 | 325 |
| port | 17.0 | 21.5 | 409 | 517 |
| workshop | 25.0 | 29.5 | 601 | 709 |
| lighthouse + archive | 33.0 | 37.5 | 793 | 901 |
| pier (dawn) | 41.0 | 45.0 | 985 | 1081 |

- `cam_keys(frames)` builds `CAM_KEYS` (t, pos, target, focus, lens) from the stop framings: each window starts on
  the stop's approved lookdev camera and drifts slowly (`DRIFT`: push-in 7% of the camera-target distance + a 3.5%
  slide right; `DRIFT_SIDE`: the lighthouse slides left, because sliding right turned the view into the
  moon's glint on the bay, a big white blur at the left edge). Each connector (3.5-4 s) has one key half way, raised by max(8, 0.3 x hop length) (z 20-43), target
  half way between the two stops, lens 26 (`CONNECTOR_LENS`).
- Interpolation: time-scaled Hermite with Catmull-Rom tangents; inside a stop window both tangents are the drift
  velocity, so the drift is a straight slow line and the spline cannot overshoot into the stop. Closest approach of
  the camera to any mesh bounding box over all 1081 frames: 5.05 (`--report`).
- Animated along the path: `shift_x` eases from the hero -0.14 to 0 over 5-7 s (`SHIFT_OFF`); f-stop = 0.035 x the
  stop's `fstop_k`, eased between windows; the lighthouse beam sweeps from its rest direction up to 0.6 rad clockwise
  (toward the north, over the land, never over the bay) and back, period 16 s (`BEAM_SWEEP`, rest at t = 0); night -> dawn (sky ramp, sky strength, sun, rim, water, exposure, lamps x0.45)
  blends over 37.5-41 s (`DAWN`) and holds dawn through the pier window.
- Render: `production/renders/render_flight.sh [out]` (chunks of `CH` frames, each under `locked.sh`, resumable).
  `world.py -- --report` prints the windows, the path every 0.5 s and the clearance without rendering.
- Encode: `python3 production/renders/encode.py` cuts `renders/desk` at `FLIGHT_STOPS` -> `public/flight/<stop>.mp4`,
  `conn-1..5.mp4` (neighbours share the boundary frame) + posters `<stop>.webp` (first frame); x264 crf 24, `-g 8`,
  1280x720, 24 fps, no audio, faststart. Seams: `python3 production/renders/seams.py` (PSNR at each clip boundary,
  fails under 35 dB; 37.8-40.3 dB at build).

## Story animation

Only scene objects move; the camera path, `FLIGHT_STOPS`, the windows and the 1081 frames are unchanged. `world.py`
drives the story per frame like the camera (`story_init` once, `apply_story(t)` in `apply_film`; the lookdev stills
never call it). Each story window is split into three equal thirds (the page swaps its copy at the same thirds):
phase 1 the situation, phase 2 the problem, phase 3 the fix and result. Before a window every piece holds its start
state, after it the end state (calm connectors, no pops). `ph(t, stop, k, a, b)` is the eased progress inside phase k.

| Stop | Phase 1 (frames) | Phase 2 (frames) | Phase 3 (frames) |
|---|---|---|---|
| gate | 217-252: red + blue racers walk to the one slot from both sides; the belt crawls (0.1/s, the snail rides it) | 253-288: both stand at the slot, leaning in; the slot ring pulses amber/red (0.6 s) | 289-325: red turns and walks through (turnstile arms turn 120 deg), blue straightens and steps back; ring calm green; the belt runs fast (1.5/s), boxes go into the store, a new box rides in at the left; eases to a stop at 325 |
| port | 409-444: three toy houses wait on the apron, each 1.2 left of its open container; the gantry drives along the quay over the first one and lowers the hook | 445-480: three lifts, 0.7 s each (hoist, drive 1.2, lower into the container, rise, drive to the next house); each container's interior light turns on as its house lands (the third lands at 489); the guard tower beacon blinks | 481-517: a green bulb on each loaded container turns on, the beacon is steady again, the empty crane drives home (x -1.7); nothing comes back out |
| workshop | 601-636: robot A's hammer arm strikes the gear 3 times (0.5 s each), sparks flash at each hit | 637-672: a gear rides the track from its left end to B's desk; B raises the magnifying glass and turns slightly toward it | 673-709: a green light turns on at B's desk front corner; B turns back, the glass returns; the gear lifts off the desk, round B's right side, into the bottom shelf slot (right) |
| lighthouse | 793-828: the beam sweeps (unchanged `BEAM_SWEEP`) | 829-864: the top-right drawer of the big orange story cabinet (`BigCab`, at the open front on the lighthouse side) slides out 0.6; the story card (`StoryCard`, 0.46 x 0.32) rises from the reading table glowing bright (emission up to 25), floats over and drops into it | 865-901: the drawer closes softly (card inside), its front and a small light in front of it glow warm and fade; the beam keeps sweeping |

- Start-state changes against the approved stills (film only): the gate racers start 2.5 left/right of the slot;
  robot A's sparks only show at the hits; the port crane starts left of the first house and the container interior
  lights are off; the travelling gear (`GearT`) starts at the track's left end, `GearB`
  (desk) and `ShelfGear1` (its shelf slot) are hidden; the magnifier rests a little lower (pivot 0.1 rad);
  the desk light (`DeskOk`, new) is off; the slot ring is unchanged (orange) until phase 2.
- Subtle life: the port tug and the pier boat bob (3.5 cm, 3.1 s) the whole film; five hamlet houses in the hero
  frame (closest to the camera) start dark and flicker on at 0.9-3.5 s.
- Port layout for the story (option A, 2026-12-10): the gantry drives along the quay (x) on rails under its feet
  (y -1.6 and 2.0). The 3 open containers (`PORT_CONT_X` -0.6, 1.8, 4.2; y 0.2; length 2.35, no roof, green `_ok`
  bulb) sit between the leg lanes so it drives over them; the story houses (`HouseIn0-2`) wait at `PORT_HOUSE_X`
  (-1.8, 0.6, 3.0). The hoist (spreader + slings, scaled cables) hangs `HOIST_DX` = 0.5 left of the crane centre so
  the front-right leg does not hide the lifted house from the stop camera. Moved out of the foot lanes: bollards 2-3
  and the mooring rope to the kerb edge, Lamp1 to (0.9, 3.0), figures to (5.95, -0.7) and (6.6, 0.6), the guard tower
  to x 7.3. The approved lifted house (`HouseLifted`) is hidden in the film; the crane starts at x -2.4 (hook -2.9).
  Feet sweep x -4.4..6.7 (crane -2.4..4.7).
- Check: `bash production/renders/anim_check.sh` (variables `WINDOWS="409:517"`, `EXTRA="408,518"` pick frames) (story windows every 6th frame + seam-side frames, 50%, 16 samples,
  -> `renders/anim-check/`), then `python3 production/renders/story_sheets.py` (-> `<stop>-sheet.jpg`).
  Dry run without rendering: `world.py -- --film --no-render --frame-list ...` prints the moving pieces.
- Street lamps (`lamp_post`): the pool spot sits inside the pole top, so it casts no shadow (`use_shadow = False`,
  like the hamlet lamps). Before, the pole blocked it and pools only showed where EEVEE's shadow buffer overflowed.
  Every frame now has the same warm pools under the lamps, and the film renders with no "Shadow buffer full" warnings.
- Film with the story: `renders/desk-v2` (the approved pre-story film stays in `renders/desk`), encoded with
  `python3 production/renders/encode.py production/renders/desk-v2`.
