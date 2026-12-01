import type { HtmlTagDescriptor, Plugin } from 'vite'

/**
 * Starts the boat's GLB downloading from the HTML, ahead of the JavaScript.
 *
 * The GLB is the one thing the opening cannot start without, and it is only
 * requested when the app runs `useGLTF.preload` — which is after the ~2 MB
 * bundle has downloaded, parsed and evaluated. Its hashed name is not known
 * until the build, so it cannot be written into `index.html` by hand; this reads
 * it out of the bundle and emits the tag.
 *
 * `as="fetch"` with `crossorigin` is what makes the browser reuse the response:
 * `GLTFLoader` reads the file with `fetch()` in CORS mode, and a preload only
 * matches a request whose mode and credentials agree with its own. A plain
 * `as="fetch"` without `crossorigin` is downloaded and then thrown away, which
 * shows as "preloaded but not used" in the console and a second download in the
 * network panel. `fetchpriority="low"` keeps it from outranking the script it is
 * waiting to be used by.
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
        if (!asset) return []
        const tag: HtmlTagDescriptor = {
          tag: 'link',
          attrs: {
            rel: 'preload',
            as: 'fetch',
            crossorigin: true,
            fetchpriority: 'low',
            href: `${base}${asset.fileName}`,
          },
          injectTo: 'head',
        }
        return [tag]
      },
    },
  }
}
