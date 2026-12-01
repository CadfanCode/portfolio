# SkepparKlar Skipper Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** After the intro, a SkepparKlar yacht sails up off the port bow, its skipper waves and says one line with a link, then sails away.

**Architecture:** A self-contained `src/skipper/` module: pure config, path and state machine (unit-tested), and a tiny eager gate that lazy-loads the 3D scene into `worldFrame`. Assets come from a new `skipper` target in the headless Blender pipeline.

**Tech Stack:** React 19, three 0.185, R3F 9, drei 10, zustand 5, vitest (node env), Blender 5.2 Flatpak, MPFB 2.0.18, ffmpeg.

**Spec:** `docs/superpowers/specs/2026-11-30-skepparklar-skipper-design.md`

## Global Constraints

- No new npm dependencies.
- Existing files that may change: `src/scene/PortfolioWorld.tsx`, `src/App.tsx`, `blender/build.py`, `package.json`, `ATTRIBUTION.md`. No others.
- Spelling is `SkepparKlar`. Link: `https://skepparklar.se/?utm_source=caibirch&utm_medium=easter_egg`.
- Colours: `#F5C21E`, `#0B4C76`, `#0B1B2B`, `#FFFFFF`. Logo is the captured PNG, never redrawn, recoloured or mirrored.
- Budgets desktop / mobile: yacht 30k / 9k tris, skipper 9k / 3.5k tris, 14 / 9 draw calls, 1024 / 512 px textures, 1.2 MB / 450 KB GLB. Initial JS +3 KB gzip or less.
- Yacht mounts in `worldFrame`. No `Math.random` in pure modules (inject it). No allocation in `useFrame`.
- Everything under the scene has its own `<Suspense fallback={null}>` and error boundary.
- The logo PNG and the base mesh are owner-approved exceptions to `blender-dev`'s "no binary image assets" rule.
- Workers do not commit. The arbiter reviews the diff, then commits, on branch `skepparklar-skipper`. No push.

## Review Focus

1. Visitor opens an exhibit or goes below mid-line: bubble hides, voice fades, timers run on, nothing reappears over the exhibit. (Task 3)
2. Tab hidden for minutes mid-visit: he resumes where he was; no jump, no instant departure. (Task 3)
3. `sessionStorage` throws (site data blocked): still shows, at most once per page load. (Task 1)
4. Visitor unmutes, or audio unblocks, while the bubble is up: speaker button state follows; no surprise playback, never two at once. (Task 10)
5. Window resized or phone rotated while he is alongside: bubble stays on screen; the stop does not jump. (Tasks 2 and 9)

---

### Task 1: Config, lines, gating helpers

**Files:** Create `src/skipper/config.ts`, `src/skipper/session.ts`. Test `src/skipper/config.test.ts`, `src/skipper/session.test.ts`.

**Interfaces — Produces:**
- `type Locale = 'en' | 'sv'`
- `type SkipperLine = { id: string; text: { en: string; sv?: string } }`
- `SKIPPER: { enabled: boolean; force: boolean; locale: Locale; link: string; lines: readonly SkipperLine[]; timings: SkipperTimings }`
- `type SkipperTimings = { startDelayS: number; arriveS: number; greetS: number; holdS: number; awayWaitS: number; farewellS: number; departS: number; readWordsPerS: number; readMinS: number }`
- `pickLine(lines, random: () => number): SkipperLine`; `lineText(line, locale): string` (falls back to `en`)
- `readMode(search: string): 'on' | 'off' | 'force'`
- `makeSession(getStorage: () => Storage): { seen(): boolean; mark(): void }`

- [ ] **Step 1: Write failing tests**

```ts
expect(SKIPPER.lines.map((l) => l.id)).toEqual(['ahoy', 'licence', 'learned', 'courses'])
for (const l of SKIPPER.lines) { expect(l.text.en).toContain('SkepparKlar'); expect(l.text.en).not.toContain('Skepparklar') }
expect(SKIPPER.link).toBe('https://skepparklar.se/?utm_source=caibirch&utm_medium=easter_egg')
expect(SKIPPER.timings).toEqual({ startDelayS: 4, arriveS: 35, greetS: 2.5, holdS: 14, awayWaitS: 60, farewellS: 2.5, departS: 40, readWordsPerS: 2.6, readMinS: 3 })
expect(SKIPPER.force).toBe(false)
expect(pickLine(SKIPPER.lines, () => 0).id).toBe('ahoy')
expect(pickLine(SKIPPER.lines, () => 0.9999).id).toBe('courses')
expect(lineText(SKIPPER.lines[0], 'sv')).toBe(SKIPPER.lines[0].text.en)
expect(readMode('?skipper=off')).toBe('off'); expect(readMode('?skipper=force')).toBe('force'); expect(readMode('')).toBe('on')
// session: getStorage throwing
const s = makeSession(() => { throw new Error('blocked') })
expect(s.seen()).toBe(false); s.mark(); expect(s.seen()).toBe(true)
```

- [ ] **Step 2:** `npx vitest run src/skipper` — Expected: FAIL, module not found.
- [ ] **Step 3:** Implement. Copy the four lines verbatim from the spec. `SKIPPER.enabled = true`. Storage key `skepparklar-skipper:seen`.
- [ ] **Step 4:** `npx vitest run src/skipper` — Expected: PASS.

### Task 2: Path

**Files:** Create `src/skipper/path.ts`, `src/skipper/dims.ts`. Test `src/skipper/path.test.ts`.

**Interfaces — Produces:**
- `dims.ts`: `YACHT = { loa: 9.5, beam: 3.1, mastTop: 12.2, helmAft: 2.95, headHeight: 2.6, logoFore: 2.8, logoAft: -2.6, logoY: 0.65 }` — metres, origin amidships at the waterline, bow -Z; `helmAft` is +Z, `logoFore`/`logoAft` are distances forward of amidships. `headHeight` is the crown above the waterline.
- `type Berth = { x: number; z: number; theta: number }` (theta is `rotation.y`, bow -Z, as `laneHeading`)
- `berthFor(aspect: number): Berth` — landscape if `aspect >= 1`
- `type PathSample = { x: number; z: number; theta: number; speed: number; fade: number }`
- `sampleArrival(berth: Berth, t: number, out: PathSample): PathSample` (t seconds, 0..35); `sampleDeparture(berth, t, out)` (0..40)

- [ ] **Step 1: Write failing tests**, sampling every 0.25 s for both berths, using `CAMERA_STOPS.cockpit`, `fovForAspect`, `ISLANDS`, `SKIRT_R`:
  - skipper eye distance at the berth: 14 ± 0.5 m (aspect 16/9), 17 ± 0.5 m (390/844)
  - projected through the landing camera at 1920x1080 and 390x844, the crown, the two logo ends on the visible side, and a bubble point 0.6 m above the crown all have |ndc x| < 0.95 and |ndc y| < 0.95
  - every sample within 60 m of path arc from the berth: `speed <= 3.7`; `speed` is 0 at arrival end and departure start; the derivative of position matches `speed` within 10%
  - position and theta continuous: no step over 3.5 m or 0.12 rad per 0.25 s; arrival ends exactly where departure starts
  - hull (9 points along LOA) never within 4 m of the visitor's hull segment z -3.8..3.8, x 0, nor inside any island at `SKIRT_R + 0.1`
  - arrival start is 150..175 m from the origin with `fade === 0`; `fade === 1` within 100 m; departure reaches `fade === 0` beyond 250 m
  - the bow is never within 40 deg of dead upwind while `speed > 1`, except during the departure tack (at most 6 s)
  - the berth argument alone determines the result: two calls with the same berth and t are equal (a rotated phone mid-visit must not move him)
- [ ] **Step 2:** Run — Expected: FAIL, module not found.
- [ ] **Step 3:** Implement: Catmull-Rom through authored control points, arc-length table built once per berth, authored speed profile integrated to distance. Heading from the tangent, blended to `berth.theta` over the last 10 m. Control points are the implementer's; the tests are the contract. If a constraint set proves unsatisfiable, stop and report which.
- [ ] **Step 4:** Run — Expected: PASS.

### Task 3: State machine

**Files:** Create `src/skipper/machine.ts`. Test `src/skipper/machine.test.ts`.

**Interfaces — Consumes:** `SkipperTimings`. **Produces:**
- `type Phase = 'idle' | 'loading' | 'approaching' | 'greeting' | 'speaking' | 'waiting' | 'farewell' | 'departing' | 'gone'`
- `type Farewell = 'shrug' | 'salute' | 'wave'`
- `type SkipperState = { phase: Phase; t: number; awayS: number; farewell: Farewell; seen: boolean }`; `INITIAL: SkipperState`
- `type Tick = { type: 'tick'; dt: number; idleAtCockpit: boolean; atOcean: boolean; weatherOk: boolean; speechS: number }`
- `type SkipperEvent = Tick | { type: 'loaded' } | { type: 'failed' } | { type: 'link' } | { type: 'close' }`
- `step(s: SkipperState, e: SkipperEvent, timings: SkipperTimings): SkipperState` (same reference if unchanged except `t`)
- `bubbleVisible(s, idleAtCockpit: boolean): boolean`; `voiceAllowed(s, idleAtCockpit): boolean`
- `weatherOk(c: { sea: number; fogFill: number }): boolean` — `sea <= 0.8 && fogFill <= 0.5`

Rules: `dt` is clamped to 0.1. The `idle` timer resets whenever not `idleAtCockpit`, and only completes when `weatherOk`. `greeting` starts only when `idleAtCockpit`; otherwise `awayS` accumulates in a held arrival and at `awayWaitS` goes straight to `departing` with `seen: false`. `seen` becomes true on entering `greeting`, when the bubble first shows. From `greeting` on, `link` gives `farewell: 'wave'`, `close` gives `'salute'`, timeout gives `'shrug'`. `atOcean` at any phase from `approaching` to `farewell` goes to `departing`; during `approaching` the scene departs from its current position. `failed` goes to `gone`. `gone` is terminal.

- [ ] **Step 1: Write failing tests**, one per rule above, plus:
  - full ignored run: 4 s idle, loaded, 35 s, greeting 2.5 s, speaking `speechS`, waiting 14 s, `farewell === 'shrug'` 2.5 s, departing 40 s, `gone`
  - Review Focus 1: in `speaking` with `idleAtCockpit: false`, `bubbleVisible` and `voiceAllowed` are false and `waiting` is still reached on time
  - Review Focus 2: one tick with `dt: 300` advances `t` by at most 0.1
  - `link` or `close` in `departing` or `gone` returns the same reference
- [ ] **Step 2:** Run — Expected: FAIL. **Step 3:** Implement. **Step 4:** Run — Expected: PASS.

### Task 4: Mount, perf recorder, baseline

**Files:** Create `src/skipper/SkipperMount.tsx`, `src/skipper/PerfRecorder.tsx`, `src/skipper/SkipperScene.tsx` (placeholder box on the real path), `src/skipper/SkipperErrorBoundary.tsx`, `src/skipper/useSkipperStore.ts`, `src/skipper/index.ts`, `scripts/skipper-bench.sh`. Modify `src/scene/PortfolioWorld.tsx` (one import; `<SkipperMount />` after `<Traffic />`).

**Interfaces — Consumes:** Tasks 1-3. **Produces:** `SkipperMount` (component); `useSkipperStore` with `{ state: SkipperState; line: SkipperLine; mode; send(e: SkipperEvent): void }`; `SkipperScene` default export, lazy-loaded.

- [ ] **Step 1:** `SkipperMount` renders null when `!SKIPPER.enabled`, mode `off`, reduced motion, or already seen (unless force). It ticks the machine in `useFrame` while `idle` and mounts `lazy(() => import('./SkipperScene'))` from `loading` on. `force` bypasses `seen` and weather. Arrival weather is `sampleConditions(t + 35)` read outside `useFrame` (the sampler returns shared objects). Session is marked when `seen` turns true.
- [ ] **Step 2:** `SkipperScene` calls `gl.compileAsync` and `gl.initTexture` while invisible, then sends `loaded`. Berth is fixed at load from the canvas aspect. The boat's pose each frame: position from the path; heave, pitch and roll by the method in `Traffic.tsx` (`PITCH_GAIN 0.55`, `ROLL_GAIN 0.65`, `heelAngle` scaled by `speed / 3.7`).
- [ ] **Step 3:** `PerfRecorder`, lazy, only with `?perf=1`: sets `gl.info.autoReset = false`, resets once per frame, records 60 s from intro-over, then `console.info('[skipper-perf] ' + JSON)` and an on-screen box with: median, p95, worst frame ms, frames over 50 ms, max draw calls, max triangles, `tier`, `dprScale` min and max.
- [ ] **Step 4:** `scripts/skipper-bench.sh <off|force> <tier> <WxH>` drives the cached Chromium against `vite preview` and prints the JSON line and the GPU renderer string.
- [ ] **Step 5:** `npx tsc -b && npm run lint && npm test && npm run build` — Expected: all pass; the `SkipperScene` chunk is separate; report the initial chunk's gzip growth (limit 3 KB).
- [ ] **Step 6:** Arbiter: run the bench with `off` and record the baseline; confirm no skipper request before the trigger.

### Task 5: Logo capture and yacht hull

**Files:** Create `blender/skipper/__init__.py`, `blender/skipper/yacht_params.py`, `blender/skipper/hull.py`, `blender/skipper/deck.py`, `blender/skipper/export.py`, `blender/skipper/verify.py`, `blender/skipper/preview.py`, `blender/skipper/README.md`, `blender/skipper/refs/skepparklar-logo.png`, `scripts/capture-skepparklar-logo.sh`. Modify `blender/build.py` (one import, one dispatch branch).

**Interfaces — Produces:** `skipper.build(collection) -> dict[str, bpy.types.Object]`; `export.write_glb(objs, path)` (Meshopt + WebP, preloads `/app/blender/lib/libmeshoptimizer.so` via ctypes `RTLD_GLOBAL`); node names `hull`, `deck`, `cockpit`, `mask_lid`, `hull_logo_port`, `hull_logo_stbd`. glTF space: bow -Z, origin amidships at the waterline, dimensions equal to `YACHT` in `src/skipper/dims.ts`.

- [ ] **Step 1:** Capture the live header logo element at device scale 16, transparent background. Arbiter compares it with the site by eye before it is used.
- [ ] **Step 2:** `verify.py` fails unless: LOA 9.5 ± 0.02, beam 3.1 ± 0.02, sole at least 0.35 above the waterline, all node names present, logo panel spans match `dims.ts`, logo UV determinant positive on both sides (not mirrored), triangle and texture budgets met.
- [ ] **Step 3:** Build hull, deck, coachroof and a wheel-steered cockpit; logo panels with 0-1 UVs; blue waterline stripe, yellow sheer line; AO in vertex colours; `mask_lid` closing the cockpit at coaming height.
- [ ] **Step 4:** `npm run model:build -- --target skipper`, then verify — Expected: exit 0. Arbiter judges the preview renders. `npm run model:build` must leave `maxi77.glb` unchanged if not run; do not rerun the boat.

### Task 6: Rig, sails and level of detail

**Files:** Create `blender/skipper/rig.py`, `blender/skipper/sails.py`, `blender/skipper/fittings.py`, `blender/skipper/lod.py`. Modify `blender/skipper/{__init__,verify,export}.py`. Output `src/assets/models/skipper/yacht-hi.glb`, `yacht-lo.glb`.

**Interfaces — Produces:** nodes `mainsail_port`, `mainsail_stbd`, `jib_port`, `jib_stbd`, `rig`, `fittings`, `wheel`. Sails carry `COLOR_0.r` = flutter weight (0 at luff and head, 1 at mid-leech). `wheel` rotates about its local Z.

- [ ] **Step 1:** Extend `verify.py`: mast top 12.2 ± 0.05; both faces of each sail carry the logo, unmirrored, its centre below 40% of luff height; flutter weight range 0..1; hi and lo within budget.
- [ ] **Step 2:** Build; logo panel on each sail face, cloth from `textures.woven_cloth` and `plank_seams`; merge by material to at most 9 (hi) and 6 (lo) yacht draw calls.
- [ ] **Step 3:** Build and verify — Expected: exit 0. Arbiter judges renders from the berth angle.

### Task 7: Skipper character

**Files:** Create `blender/skipper/body.py` (MPFB, run by hand, writes `blender/skipper/refs/body-base.glb`), `blender/skipper/character.py`, `blender/skipper/clips.py`. Output `src/assets/models/skipper/skipper-hi.glb`, `skipper-lo.glb`. Modify `ATTRIBUTION.md`.

**Interfaces — Consumes:** `wheel` position. **Produces:** one skinned mesh group, `game_engine` bone names, clips exactly `steer_idle` (loop), `wave`, `shrug`, `salute`, `talk` (additive head and jaw-line bob, upper spine up only). Origin at the feet, facing -Z.

- [ ] **Step 1:** `body.py`: enable MPFB with `default_set=True`; macro `gender 1, age 0.85, muscle 0.55, weight 0.65, height 0.55`; remove helpers; check and repair the hole seen at the temple in the decimation test.
- [ ] **Step 2:** Jacket `#F5C21E`, cap `#0B4C76`, dark trousers, boots, grey beard; hidden skin removed. Lo drops finger bones.
- [ ] **Step 3:** Verify fails unless: height 1.72..1.85, budgets met, the five clip names exist, every vertex has weights summing to 1 ± 0.01 on at most 4 bones, in `steer_idle` both hands are within 3 cm of the wheel rim, in `wave` the left one stays there.
- [ ] **Step 4:** Build with MPFB disabled — Expected: succeeds from the committed base mesh. Arbiter judges frames of every clip.

### Task 8: Real scene

**Files:** Create `src/skipper/Yacht.tsx`, `src/skipper/SkipperFigure.tsx`, `src/skipper/sailMaterial.ts`, `src/skipper/ditherFade.ts`, `src/skipper/assets.ts`. Modify `src/skipper/SkipperScene.tsx`. Test `src/skipper/assets.test.ts`.

**Interfaces — Produces:** `pickVariant(tier: QualityTier, coarsePointer: boolean): 'hi' | 'lo'` — `lo` if tier `low` or coarse; `headAnchor: Object3D` ref for Task 9.

- [ ] **Step 1:** Test `pickVariant` for all four combinations; then implement. GLB URLs via `?url`; no `useGLTF.preload`.
- [ ] **Step 2:** Render order: yacht -3, `mask_lid` -2 (`colorWrite={false}`), so the sea at 0 fails depth inside the cockpit. Lid never casts or receives shadows.
- [ ] **Step 3:** Sail vertex flutter from `COLOR_0.r`, amplitude rising as `speed` falls; dither fade with `alphaHash`-style discard so nothing becomes transparent-sorted. Every mesh `raycast={() => null}`. `<Wake lengthM={9.5}>` when `settings.traffic.wakes` and speed > 0.5. Hide the yacht when the camera is within 4 m of its centreline.
- [ ] **Step 4:** Clips by phase, 0.3 s cross-fades: approaching and waiting `steer_idle`; greeting `wave`; speaking `steer_idle` + `talk`; farewell by `state.farewell`. Dispose geometries, materials and textures on `gone`, and clear the loader cache.
- [ ] **Step 5:** Full checks as Task 4 Step 5. Arbiter: view the berth at 1920x1080 and 390x844, in `?cond=fair-breeze`, `squall` and `fog`; no water in the cockpit in squall.

### Task 9: Bubble

**Files:** Create `src/skipper/SkipperBubble.tsx`, `src/skipper/SkipperBubble.css`, `src/skipper/clampBubble.ts`. Modify `SkipperScene.tsx`. Test `src/skipper/clampBubble.test.ts`.

**Interfaces — Produces:** `clampBubble(p: { x: number; y: number; behind: boolean }, box: { w: number; h: number }, view: { w: number; h: number }, pad: number): { x: number; y: number; clamped: boolean; side: 'left' | 'right' | null }`

- [ ] **Step 1:** Failing tests: centred point unchanged; off-left and off-right clamp to `pad`; `behind` mirrors to the opposite edge; above-top clamps; a resized `view` re-clamps (Review Focus 5); a box wider than `view - 2 * pad` pins to `pad`.
- [ ] **Step 2:** Implement, then use it in drei `Html`'s `calculatePosition`, `zIndexRange={[4, 0]}`. Reserve 76 px top-right at 640 px or below, and 76 px bottom.
- [ ] **Step 3:** Markup: container `role="group"` `aria-label="Message from the SkepparKlar skipper"`; text in `aria-live="polite"`; link text `Visit SkepparKlar`, `aria-label="Visit SkepparKlar (opens in a new tab)"`, `target="_blank" rel="noopener"`; close `aria-label="Close message"`. 44 px targets. Escape only inside. Focus never moved on open; on close, focus goes nowhere unexpected (blur to body).
- [ ] **Step 4:** Full checks. Arbiter: keyboard-only pass, 390 px pass.

### Task 10: Voice

**Files:** Create `src/skipper/voice.ts`, `src/skipper/voiceState.ts`, `scripts/skipper-voice.sh`, `files/skipper-voice/README.md`, `src/skipper/voice/.gitkeep`. Modify `package.json` (`skipper:voice`), `SkipperBubble.tsx`, `SkipperScene.tsx`. Test `src/skipper/voiceState.test.ts`.

**Interfaces — Produces:** `voiceButton(i: { hasClip: boolean; enabled: boolean; running: boolean }): 'none' | 'tap' | 'replay'`; `speechSeconds(text: string, clipS: number | null, t: SkipperTimings): number`; `createVoice(ctx, url): { load(): Promise<number>; play(): void; fade(): void; dispose(): void }`.

- [ ] **Step 1:** Failing tests: no clip gives `none`; muted gives `none`; not running gives `tap`; running gives `replay`; toggling `enabled` false then true changes the button and nothing else (Review Focus 4); `speechSeconds` returns the clip length, else words / 2.6 with a floor of 3.
- [ ] **Step 2:** Implement. Clips found by `import.meta.glob('./voice/*.m4a', { query: '?url', import: 'default', eager: true })`. Autoplay only if `context.state === 'running'` on entering `speaking`. `play()` stops any current source. Use `getSoundscape()?.context`, own gain to `destination`.
- [ ] **Step 3:** Script: trims silence, `loudnorm` to -16 LUFS, mono AAC 64 kbps, fails on unknown ids, warns above 60 KB. Arbiter: run it on a generated test tone outside the repo tree; leave no clip committed.
- [ ] **Step 4:** Full checks.

### Task 11: Reduced-motion banner

**Files:** Create `src/skipper/SkipperBanner.tsx`, `src/skipper/SkipperBanner.css`. Modify `src/App.tsx` (one import, one element).

- [ ] **Step 1:** Shows only when reduced motion, enabled, not off, not seen, intro done and idle at the cockpit for 4 s. Same line, link and close markup as Task 9. Static, no transition. Hidden during exhibits and close-ups. Marks the session on show. Loads no GLB, no voice.
- [ ] **Step 2:** Full checks. Arbiter: emulate reduced motion; confirm no `skipper` GLB or scene chunk is requested.

### Task 12: Measure and hand over

- [ ] **Step 1:** `checker`: `npx tsc -b`, `npm run lint`, `npm test`, `npm run build`, skipper verify; list changed existing files against the allowed five.
- [ ] **Step 2:** Arbiter: bench `off` against `force`, high and low tier, 1920x1080 and 390x844; GLB bytes and gzip delta against budget.
- [ ] **Step 3:** Whole-branch review. Give the owner the two phone URLs (`?skipper=off&perf=1&quality=low`, `?skipper=force&perf=1&quality=low`), a tweak guide and the numbers. Phone acceptance stays open until the owner reports.
