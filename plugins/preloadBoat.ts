/// <reference lib="dom" />
import type { HtmlTagDescriptor, Plugin } from 'vite'
import { BOOT_BOAT, BOOT_START } from '../src/bootStages.ts'

/**
 * Runs in the page before any bundle: fetches the boat, shows its bytes on the loading
 * bar, and leaves the finished buffer on `window.__boatDownload` for `src/bootProgress.ts`
 * to hand to the loader. Serialised into the HTML, so it may use nothing from outside.
 */
function startDownload(url: string, total: number, from: number, to: number): void {
  const fill = document.querySelector<HTMLElement>('.boot-progress__fill')
  const label = document.querySelector('.boot-progress__label')
  const show = (f: number) => {
    const at = from + (to - from) * Math.min(f, 1)
    if (fill) {
      fill.style.animation = 'none'
      fill.style.transform = `scaleX(${at})`
    }
    if (label) label.textContent = `Loading ${Math.round(at * 100)}%`
  }
  const w = window as unknown as { __boatDownload?: Promise<ArrayBuffer> }
  w.__boatDownload = fetch(url, { priority: 'low' } as RequestInit).then(async (r) => {
    if (!r.ok || !r.body) throw new Error(`boat ${r.status}`)
    const reader = r.body.getReader()
    const chunks: BlobPart[] = []
    let loaded = 0
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      chunks.push(value)
      loaded += value.byteLength
      show(loaded / total)
    }
    return new Blob(chunks).arrayBuffer()
  })
  // Handled where it is used; this only keeps a failure from being reported as unhandled before then.
  w.__boatDownload.catch(() => {})
}

/**
 * Starts the boat's GLB downloading from the HTML, ahead of the JavaScript.
 *
 * The GLB is the one thing the opening cannot start without, and left to itself it is
 * only requested when the app runs `useGLTF.preload`, which is after the ~2 MB bundle has
 * downloaded, parsed and evaluated. Its hashed name is not known until the build, so it
 * cannot be written into `index.html` by hand; this reads it out of the bundle.
 *
 * An inline script rather than `<link rel="preload">`, because a preload reports nothing
 * until it is done, and the boat is most of what a visitor waits for: its bytes are the
 * loading bar. The total is the file's own size, because the server compresses the
 * response and its Content-Length counts different bytes from the ones read here.
 *
 * Build only. In development the model is served unhashed from the source tree
 * and the dev server has no bundle to read.
 */
export function preloadBoatPlugin(): Plugin {
  let base = '/'
  return {
    name: 'portfolio:preload-boat',
    apply: 'build',
    configResolved(config) {
      base = config.base
    },
    transformIndexHtml: {
      order: 'post',
      handler(_html, ctx) {
        const asset = Object.values(ctx.bundle ?? {}).find(
          (file) => file.type === 'asset' && /(^|\/)maxi77-[^/]+\.glb$/.test(file.fileName),
        )
        if (!asset || asset.type !== 'asset') return []
        const args = [`${base}${asset.fileName}`, asset.source.length, BOOT_START, BOOT_BOAT]
        const tag: HtmlTagDescriptor = {
          tag: 'script',
          children: `(${startDownload.toString()})(${args.map((a) => JSON.stringify(a)).join(',')})`,
          // The bar it draws on is above it in the body.
          injectTo: 'body',
        }
        return [tag]
      },
    },
  }
}
