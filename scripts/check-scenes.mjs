// Plays every story scene without a browser and fails when a moving packet appears, vanishes or
// jumps in the middle of its path (it must start at one node and arrive at the other).
//   npm run test:scenes
import { SCENES } from '../src/gl/scenes.js'

const DT = 1 / 60, END = 0.12 // how close to a node counts as "at the node"; one frame moves well under this
let bad = 0
for (const [key, sc] of Object.entries(SCENES)) {
  const byId = Object.fromEntries(sc.nodes.map((n) => [n.id, n]))
  const problems = new Map()
  const note = (what, t) => { if (!problems.has(what)) problems.set(what, t) }
  let prev = new Map()
  for (let f = 0; f * DT < sc.dur * 2; f++) { // two rounds, so the loop point is checked too
    const t = (f * DT) % sc.dur, now = new Map()
    sc.play({
      pkt(a, b, p) {
        if (!(p >= 0 && p <= 1)) return
        const k = a + '→' + b
        now.set(k, [...(now.get(k) || []), p])
      },
      pkt2() {}, dot() {}, node() {}, edge() {}, cap() {},
      pos: (id) => [byId[id].x, byId[id].y], row: () => [0, 1, 0],
    }, t)
    for (const k of new Set([...prev.keys(), ...now.keys()])) {
      const left = [...(now.get(k) || [])]
      for (const p of prev.get(k) || []) { // match each packet with its nearest place in the next frame
        const i = left.findIndex((q) => Math.abs(q - p) < 0.08)
        if (i >= 0) left.splice(i, 1)
        else if (p > END && p < 1 - END) note(`${k} vanishes at ${Math.round(p * 100)}%`, t)
      }
      for (const q of left) if (f && q > END && q < 1 - END) note(`${k} appears at ${Math.round(q * 100)}%`, t)
    }
    prev = now
  }
  const list = [...problems].filter(([w]) => !(sc.holds || []).some((h) => w.startsWith(h)))
  bad += list.length
  console.log(`${list.length ? 'FAIL' : 'ok  '} ${key}`)
  for (const [w, t] of list) console.log(`       ${t.toFixed(2)}s  ${w}`)
}
process.exit(bad ? 1 : 0)
