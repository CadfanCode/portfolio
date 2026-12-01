import { LoaderUtils } from 'three'
import type { Loader } from 'three'
import type { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { BOOT_BOAT, BOOT_START } from './bootStages'

/**
 * The loading bar under the title: a real measure of the load, from the first paint
 * to the moment the camera leaves the title for the boat.
 *
 * The bar is static HTML in `index.html`, so it is there before any JavaScript, and
 * is driven first by the boat's bytes, which a script in the page counts as they arrive
 * (`plugins/preloadBoat.ts`). From here on it is driven by what has actually happened, as
 * fractions of the whole opening below. The fill only ever moves forward, and moves by
 * CSS transition, so it keeps gliding through the main-thread stalls that loading a
 * 3D scene is made of.
 */
const AT = {
  /** The world has been built from it and its shaders are compiling. */
  built: 0.6,
  /** Shaders compiled; textures fill the stretch to `textures`. */
  compiled: 0.74,
  textures: 0.82,
  /** Everything is ready and the title hold begins, which fills the rest. */
  ready: 0.85,
} as const

/** Seconds a step takes to be shown, so the bar glides between reports. */
const STEP_S = 0.3
/** Seconds over which the bar eases through the compile, which reports nothing until it is done. */
const COMPILE_S = 2.5
/** Must outlast the fade on `#boot-progress.boot-leaving`. */
const LEAVE_MS = 500

const clamp01 = (x: number) => Math.min(Math.max(x, 0), 1)

/** Where the bar stands with `loaded` of `total` bytes of the boat down. */
export function boatFraction(loaded: number, total: number): number {
  return BOOT_START + (BOOT_BOAT - BOOT_START) * (total > 0 ? clamp01(loaded / total) : 0)
}

/** Where the bar stands with `done` of `total` textures uploaded. */
export function textureFraction(done: number, total: number): number {
  return AT.compiled + (AT.textures - AT.compiled) * (total > 0 ? clamp01(done / total) : 1)
}

const el = typeof document === 'undefined' ? null : document.getElementById('boot-progress')
const fill = el?.querySelector<HTMLElement>('.boot-progress__fill') ?? null
const label = el?.querySelector<HTMLElement>('.boot-progress__label') ?? null

let target = 0
let words = 'Loading'

/** How full the bar looks right now, mid-transition or not. */
function shown(): number {
  if (!fill) return 0
  const m = getComputedStyle(fill).transform
  return m === 'none' ? 1 : Number.parseFloat(m.slice(m.indexOf('(') + 1)) || 0
}

function advance(to: number, seconds = STEP_S): void {
  if (!fill || to <= target) return
  target = to
  // Frozen where it stands, then sent on: the layout read between the two is what
  // makes the browser start the transition from here rather than from its last target.
  const from = shown()
  fill.style.animation = 'none'
  fill.style.transition = 'none'
  fill.style.transform = `scaleX(${from})`
  void fill.offsetWidth
  fill.style.transition = `transform ${seconds}s linear`
  fill.style.transform = `scaleX(${Math.max(from, to)})`
}

/** The number, read off the bar itself so the two cannot disagree. */
function tick(): void {
  const pct = Math.round(shown() * 100)
  el?.setAttribute('aria-valuenow', String(pct))
  if (label) label.textContent = `${words} ${pct}%`
}

const ticker = el ? setInterval(tick, 100) : undefined

const tracked = new WeakSet<Loader>()

/** The download the page began before this script existed, where there is one. */
type Page = { __boatDownload?: Promise<ArrayBuffer> }

/**
 * An `extendLoader` for `useGLTF`: gives the loader the boat the page has been
 * downloading. Where it has not (development) or that failed, the loader fetches it as
 * it would have, and reports the bytes here instead.
 */
export function takeBoatDownload(loader: Loader): void {
  if (tracked.has(loader)) return
  tracked.add(loader)
  const gltf = loader as GLTFLoader
  const load = gltf.load.bind(gltf)
  gltf.load = (url, ok, progress, err) => {
    // R3F keeps one loader for every model on the site; only the boat is the bar's business.
    if (!url.includes('maxi77')) return load(url, ok, progress, err)
    const fetchIt = () =>
      load(
        url,
        ok,
        (e) => {
          advance(boatFraction(e.loaded, __BOAT_BYTES__))
          progress?.(e)
        },
        err,
      )
    const page = window as unknown as Page
    const early = page.__boatDownload
    delete page.__boatDownload
    if (!early) return fetchIt()
    early.then((buffer) => gltf.parse(buffer, LoaderUtils.extractUrlBase(url), ok, err), fetchIt)
  }
}

/** The world is built and its shaders have been handed to the driver. */
export function bootBuilt(): void {
  advance(AT.built, 0.1)
  advance(AT.compiled - 0.01, COMPILE_S)
}

export function bootTextures(done: number, total: number): void {
  advance(textureFraction(done, total))
}

/** The title hold has begun; the bar reaches the end as the title starts to leave. */
export function bootHold(seconds: number): void {
  words = 'Setting sail…'
  advance(AT.ready, 0.1)
  advance(1, Math.max(seconds, 0.1))
}

/** Fades the bar out and removes it. Safe to call more than once. */
export function bootLeave(): void {
  if (!el || el.classList.contains('boot-leaving')) return
  advance(1, 0.15)
  el.classList.add('boot-leaving')
  setTimeout(() => {
    clearInterval(ticker)
    el.remove()
  }, LEAVE_MS)
}
