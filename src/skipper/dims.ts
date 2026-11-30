/**
 * The yacht's authored dimensions, in metres. Origin amidships at the
 * waterline, bow towards -Z. These are the numbers the berth framing in
 * `path.ts` is solved against, and the numbers the Blender build must hit.
 */
export const YACHT = {
  loa: 9.5,
  beam: 3.1,
  mastTop: 12.2,
  /** How far abaft amidships (+Z) the helm stands. */
  helmAft: 2.95,
  /** Crown of the skipper's head above the waterline. */
  headHeight: 2.6,
  /** Distance forward of amidships of the logo's leading edge. */
  logoFore: 2.8,
  /** Same, for the trailing edge. Negative: it sits abaft amidships. */
  logoAft: -2.6,
  /** Height of the logo's centre above the waterline. */
  logoY: 0.65,
} as const
