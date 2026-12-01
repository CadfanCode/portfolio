import type { QualityTier } from '../scene/quality'
import yachtHi from '../assets/models/skipper/yacht-hi.glb?url'
import yachtLo from '../assets/models/skipper/yacht-lo.glb?url'
import skipperHi from '../assets/models/skipper/skipper-hi.glb?url'
import skipperLo from '../assets/models/skipper/skipper-lo.glb?url'

/** Which of the two authored resolutions of the yacht and the skipper to load. */
export type Variant = 'hi' | 'lo'

/** Both models' URLs per variant. Never preloaded: nobody pays for them until a visit starts. */
export const MODEL_URLS: Record<Variant, { yacht: string; skipper: string }> = {
  hi: { yacht: yachtHi, skipper: skipperHi },
  lo: { yacht: yachtLo, skipper: skipperLo },
}

/**
 * The low-poly variant on the lowest quality tier and on phones and tablets,
 * where the 9k-triangle yacht is what the draw budget was written for.
 */
export function pickVariant(tier: QualityTier, coarsePointer: boolean): Variant {
  return tier === 'low' || coarsePointer ? 'lo' : 'hi'
}
