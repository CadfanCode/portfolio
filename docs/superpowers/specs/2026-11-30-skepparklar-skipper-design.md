# SkepparKlar Skipper — Design

> **Amended 2026-12-01, owner's corrections.** These replace what is below where they differ:
> the yacht no longer sails in. She lies 4 m off the port side, parallel and cockpit to
> cockpit, from the moment the clouds part, and loads beside the boat behind the title. She
> stays through every change of view, and the visit's clock stops while the visitor is below
> or in a close-up. Closing the bubble gets "Ok, suit yourself landlubber! Sail safe!" before
> she leaves. The weather gate, the two berths and the arrival path are gone.

Date: 2026-11-30
Status: approved 2026-11-30, plan written

Marks: **[owner]** = decided by Cai. **[call]** = proposed by the arbiter, open to correction.

## Intent

A fun promotion on caibirch.com for the owner's e-learning platform, SkepparKlar.
After the intro has finished, a sailing yacht in SkepparKlar livery sails up, its
over-keen skipper waves and delivers one line with a link, then sails away.

## Goals

- **[owner]** Once per browser session, after the intro has fully finished.
- **[owner]** Always a sailing boat. Unmistakably SkepparKlar: logo large on both sides
  of the hull, and on mainsail and jib.
- **[owner]** Realistic, rigged skipper; comic bubble with a real link; voice; leaves by
  himself, on close, or happily on click.
- **[owner]** One flag switches it off. Lines, timings and flags in one config file.

## Non-goals

- Any change to the intro, existing content, styling or behaviour.
- A general NPC or dialogue system. Docking, collisions, real sailing physics.
- Swedish lines now. The config must accept them later without code changes.

## Anti-goals (would be failure even if it works)

- Slower first load, or a hitch when the yacht appears.
- A logo that is redrawn, recoloured, or mirrored on one side.
- A visitor who never sees him because he is out of frame.
- Nagging: repeats in a session, stealing keyboard focus, blocking exhibits.

## Facts this rests on

| Fact | Source |
| --- | --- |
| Intro over = `intro==='done' && scene==='cockpit' && !isTransitioning && focus===null` (our composition; `intro` only leaves `pending` after the boat GLB has loaded) | `state/useSceneStore.ts`, `CameraRig.tsx` |
| Landing eye `[0.34,1.62,3.15]`, target `[0,1.1,-1.5]`; visible bearing -44..+36 deg at 16:9, -24..+15 deg at 390x844 | `cameraStops.ts`, computed |
| From the eye, 1.8 m man: 14 m = ~149 px at 1080p; 17 m = ~58 px on that phone. Frame width there: 23.2 m and 12.1 m | computed |
| Weather loops (26 s dwell, 16 s fade): fair breeze, chop, squall, clearing, fog, calm. Fog density ~0.054 hides about 40% at 14 m | `conditions.ts:46-62` |
| Hull speed of a 9.5 m yacht is ~3.7 m/s | computed |
| Vessels mount in `worldFrame`; `sampleHeight(x,z,t,amp)` with `state.clock.elapsedTime` and `sampleConditions(t).seaAmp` | `traffic/Traffic.tsx`, `water/waves.ts:132` |
| Only the visitor's hull is cut out of the sea | `Ocean.tsx:285` |
| Shadow camera covers x +/-7 m, +9/-9 m round the origin | `PortfolioWorld.tsx` |
| `<Suspense>` wraps the whole world: anything suspending inside blanks it | `SceneCanvas.tsx:58` |
| Wind blows toward (cos 18, sin 18) in XZ, i.e. from port, slightly ahead | `wind.ts:28` |
| Ocean-stop camera orbits at ~14 m radius, full azimuth | `cameraStops.ts` |
| `getSoundscape()` returns the shared AudioContext; mute suspends it; `useAudioStore` has `enabled`, `blocked` | `scene/audio/engine.ts` |
| `prefersReducedMotion()` exists and is live | `scene/introFlight.ts` |
| Parrot chat is the only drei `<Html>`, `zIndexRange [4,0]` | `parrot/ParrotAssistant.tsx:133` |

Tested 2026-11-30 (throwaway): MPFB 2.0.18 builds a male body with the 53-bone
`game_engine` rig headless in 2 s. Two conditions: enable with
`addon_utils.enable('bl_ext.user_default.mpfb', default_set=True)` under
`--factory-startup` (saved prefs stay untouched), and preload
`/app/blender/lib/libmeshoptimizer.so` with `ctypes` RTLD_GLOBAL, because the Flatpak
exporter cannot find it. All 137 blocks of the resulting `EXT_meshopt_compression` +
WebP GLB decoded with the three-stdlib decoder drei uses, positions matching.
Not yet tested in a browser.

## Approaches

| Decision | Options | Picked |
| --- | --- | --- |
| Stopping place | Truly abeam (off-screen) / off the port bow, in frame | **[owner]** Port bow |
| Yacht | Re-run Maxi builders with new params (same boat, repainted; `params` is module-global) / download (style and licence mismatch) / new module on the generic helpers | **[call]** New module |
| Skipper | Modelled from primitives (mannequin) / Blender Studio base mesh (rig from scratch) / MPFB | **[owner]** MPFB |
| Water in cockpit | Second cut-out in `Ocean.tsx` (edits existing shader) / depth mask | **[call]** Depth mask |
| Compression | Draco (decoder fetched from a CDN, no animation) / KTX2 (new tooling and transcoder) / Meshopt + WebP from Blender itself | **[call]** Meshopt + WebP |
| Voice | Local TTS / hosted TTS / owner records | **[owner]** Owner records later |

## Behaviour

Phases: `idle → loading → approaching → greeting → speaking → waiting → farewell →
departing → gone`.

1. **Trigger.** Intro-over condition holds for 4 s. Then load, then compile shaders and
   upload textures while invisible. **[call]** Not started if the weather now or at
   arrival has fog above 0.5 or sea above 0.8; it waits for the next preset that
   qualifies. Weather turning later is fine. `force` skips this gate.
2. **Approach (~35 s).** Dither-fades in ~160 m ahead, curves in on a reach, eases off
   and rounds up into the wind. **[call]** The far leg is faster than a real yacht, where
   it cannot be judged; the last 60 m stays at or below 3.7 m/s. Reuses traffic's `Wake`
   on the tiers that have it. Distances are from the cockpit eye to the skipper: 14 m
   on landscape, 17 m on portrait, off the port bow, bow to the WSW, so hull and leeward
   sail logos face the visitor and the helm is the near end. Portrait turns the hull more
   three-quarter so it is foreshortened. In the landing view at both 1920x1080 and
   390x844 these must be in frame: skipper, bubble and the whole near-side hull logo. The
   masthead and bow tip may crop. The sail logo sits low enough to be seen on the phone.
   Sails luff once stopped.
3. **Motion.** Heave, pitch, roll and heel from the sea the visitor sees, every frame.
   Built from clamped deltas, so a hidden tab pauses him.
4. **Greeting.** One hand leaves the wheel; he waves. Bubble appears above him.
5. **Speaking.** Voice plus head bob if a clip exists, otherwise the bob runs for a
   reading-time estimate.
6. **Waiting.** 14 s by default after the line ends.
7. **Farewell.** Ignored: shrug. Closed: quick salute. Link clicked: happy wave.
8. **Departure (~40 s).** Same speed rule. Tacks away to the north between the islands,
   dither-fades out beyond ~250 m, then everything unmounts and is disposed. `gone` is
   terminal for the page load.

Interruptions **[call]**: bubble is hidden in the cabin, during transitions, close-ups
and exhibits. Leave the cockpit before he speaks: he waits up to 60 s, then goes. Leave
while he speaks: voice fades, timers continue. Ocean stop: he departs, and the yacht is
hidden if the camera comes within 4 m of it. Session flag is written when the bubble
first shows, inside try/catch; if storage throws, it shows once per page load. If he
leaves unseen, the flag stays unwritten, so the next page load tries again.

Reduced motion **[owner]**: no boat, no 3D assets, no autoplayed voice; a static DOM
banner with the same line, link and close button. Same once-per-session rule, same 4 s
delay (the loading veil is gone by then).

Load failure (GLB or chunk): silent. No retry, no visible error.

## Bubble

HTML via drei `<Html>`, anchored above his head, clamped to the viewport edges when he
is off-screen (the tail hides). Real `<a target="_blank" rel="noopener">` to
`https://skepparklar.se/?utm_source=caibirch&utm_medium=easter_egg`; close button;
speaker button when needed. Line announced with `aria-live="polite"`; focus is never
moved; Escape closes only when focus is inside. Targets at least 44 px. Must not cover
the sound toggle or the parrot chat.

## Voice

Owner records; raw takes go in `files/skipper-voice/<line-id>.*`. `npm run skipper:voice`
(ffmpeg, already installed) trims, levels and writes mono AAC to
`src/skipper/voice/<line-id>.m4a`, target 60 KB or less. Dropping the file in is the
whole update. Only the chosen line's clip is fetched, after the trigger. Played through
the shared AudioContext, so mute and hidden-tab already apply.

| State | Behaviour |
| --- | --- |
| No clip for this line | No speaker button; bubble only. This is the state at first release |
| Visitor muted the site | Silent, no speaker button |
| Autoplay blocked | Speaker button; tapping it plays |
| Audio running | Plays; the button replays |

## Lines

Ids `ahoy`, `licence`, `learned`, `courses`; text per locale (`en` now, `sv` optional).
Spelling is **SkepparKlar [owner]**:

- Ahoy! Have you seen SkepparKlar? Best thing since sliced bread!
- Oi! You there! Still sailing without a licence? SkepparKlar, mate. Trust me.
- I learned everything I know on SkepparKlar. Well, nearly everything. I still can't park.
- Förarintyg, Kustskepparintyg, VHF... it's all on SkepparKlar! Go on, have a look!

## Brand **[owner: same logo and colours as skepparklar.se]**

Logo captured by loading skepparklar.se in the headless Chromium already on this machine
and screenshotting the real header logo element (K flag SVG + "SkepparKlar" in Bricolage
Grotesque 700, -0.02em) at high device scale on a transparent background. Nothing is
composed by hand. Committed as a PNG so builds need no network. Flag
always left of the wordmark, readable from both sides: port, starboard, and each face of
each sail carry their own UVs.

| Colour | Use |
| --- | --- |
| `#F5C21E` | flag, sheer line, jacket, link button |
| `#0B4C76` | flag, waterline stripe, cap |
| `#0B1B2B` | wordmark, flag border, bubble text |
| `#FFFFFF` | hull, sails, bubble |

Flag, wordmark and border match the site; the rest of the livery is **[call]**.

## Assets

`blender/skipper/`, reached by `npm run model:build -- --target skipper`. Yacht: ~9.5 m
wheel-steered cruiser, high cockpit sole, baked ambient occlusion in vertex colours
(sun shadows do not reach it), depth-mask lid. Skipper: MPFB body, scripted jacket, cap
and beard; clips `steer_idle`, `wave`, `shrug`, `salute`, `talk`. The generated base
mesh is committed so rebuilding needs no MPFB. MakeHuman credit in `ATTRIBUTION.md`.

| Budget | Desktop | Mobile |
| --- | --- | --- |
| Yacht triangles | 30k | 9k |
| Skipper triangles | 9k | 3.5k |
| Draw calls | 14 | 9 |
| Largest texture | 1024 | 512 |
| GLB total | 1.2 MB | 450 KB |

Mobile file when tier is `low` or the pointer is coarse **[call]**.

## Code

`src/skipper/`: `config.ts`, `path.ts` and `machine.ts` (pure, unit-tested), the lazy 3D
scene, bubble, voice, reduced-motion banner, `index.ts`. Its own `<Suspense>` and error
boundary. No raycast targets on the yacht. Seeded or injected randomness in pure modules.

Existing files touched, and nothing else: `PortfolioWorld.tsx` (mount in `worldFrame`),
`App.tsx` (mount banner), `blender/build.py` (dispatch), `package.json` (one script),
`ATTRIBUTION.md`.

Config: `enabled`, `force`, `locale`, lines, timings, link. URL: `?skipper=force|off`.
`enabled: false` or `off` fetches nothing.

## Performance acceptance

`?perf=1` is new: a recorder in `src/skipper/`, lazy-loaded from the same mount, so
`SceneCanvas.tsx` is untouched. It records median, p95 and worst frame time, draw calls,
triangles and `dprScale`. Runs pin `?quality=`, and a run where `dprScale` moved is
reported as such, because `QualityMonitor` would otherwise hide the cost.
`?skipper=off&perf=1` is the "before" of the same build. The owner runs both on a
mid-range phone; the arbiter runs them in headless Chromium here.

- No skipper request before the trigger; initial JS grows by 3 KB gzip or less.
- Median frame time within 1 ms and p95 within 2 ms of "before", on the phone.
- No frame over 50 ms when the yacht appears. Draw calls and triangles within budget.

## Working method

Branch `skepparklar-skipper`, local commits, no push or deploy without the owner. Sonnet
workers write; the arbiter reviews every diff and judges visuals; `checker` verifies.

## Left to the builder

Exact path control points and easing, yacht lines and fittings, clip timing, bubble
styling within the brand table, module boundaries inside `src/skipper/`, sail shader.
