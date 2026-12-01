import { useEffect, useState } from 'react'
import hikingUrl from '../../../assets/textures/about/hiking.jpg?url'
import rideThumbnailUrl from '../../../assets/textures/about/ride-thumbnail.jpg?url'
import skiingUrl from '../../../assets/textures/about/skiing.jpg?url'
import type { AboutPagePhotos } from './renderAboutPage'

/** Everything the book's pages paint from a file. */
export type AboutImages = {
  photos: AboutPagePhotos
  videoThumb: HTMLImageElement
}

function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image()
    image.onload = () => resolve(image)
    image.onerror = () => reject(new Error(`about: could not load ${url}`))
    image.src = url
  })
}

let loaded: AboutImages | null = null
let inFlight: Promise<AboutImages> | null = null

/**
 * Starts (once) loading the three images and resolves with them. Called by the
 * exhibit's `preload` after the opening flight, and by `useAboutImages` if the
 * visitor opens the book first.
 *
 * Plain `Image`s rather than drei's `useTexture`, which these used to be: the
 * pages are painted onto canvases, so the images never needed to be textures,
 * and `useTexture` *suspends* — which put the whole book, and with it the
 * world's boundary, behind a 1.5 MB download.
 */
export function preloadAboutImages(): Promise<AboutImages> {
  inFlight ??= Promise.all([
    loadImage(hikingUrl),
    loadImage(skiingUrl),
    loadImage(rideThumbnailUrl),
  ]).then(([hiking, skiing, videoThumb]) => {
    loaded = { photos: { hiking, skiing }, videoThumb }
    return loaded
  })
  // A failed load should be retried the next time the book opens, not cached.
  inFlight.catch(() => {
    inFlight = null
  })
  return inFlight
}

/**
 * The book's images, or null until they have arrived. Never suspends: the book
 * renders closed and opens on blank photo frames, and repaints once they land
 * (the page textures are keyed on this, see `usePageTextures`).
 */
export function useAboutImages(): AboutImages | null {
  const [images, setImages] = useState<AboutImages | null>(loaded)

  useEffect(() => {
    if (images) return
    let cancelled = false
    preloadAboutImages().then(
      (value) => {
        if (!cancelled) setImages(value)
      },
      () => {},
    )
    return () => {
      cancelled = true
    }
  }, [images])

  return images
}
