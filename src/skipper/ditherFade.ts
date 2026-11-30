import type { Material, WebGLProgramParametersWithUniforms } from 'three'

/**
 * How much of the yacht and the skipper is there, 0 to 1, shared by every
 * material that went through `ditherFade`. One uniform object rather than one per
 * shader because the whole vessel dissolves as one, so a single write a frame
 * moves all of it.
 */
export const fadeUniform = { value: 1 }

/**
 * A screen-door fade: below `uFade` a fragment survives and above it is
 * discarded, by interleaved gradient noise on the pixel's own coordinates. The
 * point is that nothing becomes `transparent`, so the yacht stays in the opaque
 * pass with its depth intact, and the depth mask that keeps the sea out of the
 * cockpit keeps working while the hull dissolves in over 160 m of haze.
 */
const DISCARD = /* glsl */ `
  uniform float uFade;
  float ditherNoise() {
    return fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
  }
`

/**
 * Emissive fill, as a multiple of the diffuse colour, for the paint and for the
 * logo. The yacht is seen backlit by the sun, where a lit surface goes olive and
 * grey, so a share of the albedo is added back as light of its own. The scene
 * scales both by the daylight each frame, so the fill dies with the sun in a
 * squall or fog rather than glowing in it.
 */
export const fillUniform = { value: 0.28 }
export const logoFillUniform = { value: 0.42 }
/** The skipper's own, a little stronger: skin and oilskins go muddier than paint when backlit. */
export const figureFillUniform = { value: 0.4 }

type ShaderPatch = (shader: WebGLProgramParametersWithUniforms) => void

/**
 * Patches the material to dissolve with `fadeUniform`, running `extend` on the
 * same shader first when the material wants its own patch too (the sails).
 *
 * `key` names the variant: the program cache key must be stable and different
 * from a plain material's, or three.js would share one program between a patched
 * and an unpatched material and the patch would silently go missing on one.
 */
export function ditherFade(material: Material, key: string, extend?: ShaderPatch): void {
  material.onBeforeCompile = (shader) => {
    extend?.(shader)
    shader.uniforms.uFade = fadeUniform
    // Only lit materials have `emissivemap_fragment`; an unlit one has nothing to add to.
    shader.uniforms.uFill = key === 'figure' ? figureFillUniform : key.includes('logo') ? logoFillUniform : fillUniform
    shader.fragmentShader = shader.fragmentShader
      .replace('void main() {', 'uniform float uFill;\nvoid main() {')
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n  totalEmissiveRadiance += diffuseColor.rgb * uFill;')
    shader.fragmentShader = shader.fragmentShader
      .replace('void main() {', `${DISCARD}\nvoid main() {`)
      .replace('#include <clipping_planes_fragment>', '#include <clipping_planes_fragment>\n  if (ditherNoise() > uFade) discard;')
  }
  material.customProgramCacheKey = () => `skipper-fade-${key}`
  material.needsUpdate = true
}
