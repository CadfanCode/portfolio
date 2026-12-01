import { useGLTF } from '@react-three/drei'
import { MODEL_URLS } from './assets'

/**
 * Drops both resolutions of both models from the loader's cache. A load that
 * times out leaves the scene suspended and never mounted, so no cleanup of its
 * own ever runs; whatever the loader had already fetched is released from here.
 * A separate module, imported only when needed, so the initial bundle never
 * carries the loader.
 */
export function clearModels(): void {
  for (const v of Object.values(MODEL_URLS)) {
    useGLTF.clear(v.yacht)
    useGLTF.clear(v.skipper)
  }
}
