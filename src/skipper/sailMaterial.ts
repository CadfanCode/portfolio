import { Float32BufferAttribute, Matrix4 } from 'three'
import type { BufferGeometry, Mesh, Object3D, WebGLProgramParametersWithUniforms } from 'three'

/**
 * Driven once a frame by `Yacht` and shared by every sail shader, so there is no
 * list of compiled programs to walk.
 */
export const sailUniforms = {
  uTime: { value: 0 },
  /** Peak displacement in metres at full flutter weight. Rises as the yacht slows and the sails luff. */
  uAmp: { value: 0.05 },
  /** The smoothed tack, never exactly 0: the cloth's x is scaled by it, so +1 is the authored side and -1 its mirror. */
  uSide: { value: 1 },
}

/**
 * The sail exporter's `COLOR_0` is data, not a tint: red is the flutter weight
 * (0 at the luff and the head, 1 at mid-leech). three.js turns it into a vertex
 * colour whenever the attribute is present, which would colour the luff cyan, so
 * the material drops `vertexColors` and the geometry hands the attribute over
 * under a name the loader does not know.
 */
export function moveFlutterAttribute(geometry: BufferGeometry): void {
  const color = geometry.getAttribute('color')
  if (!color) return
  geometry.setAttribute('flutterColor', color)
  geometry.deleteAttribute('color')
}

/**
 * The vertex half of the flutter: cloth pushed athwartships by two out-of-step
 * sines, weighted by `flutterColor.r`. The cloth and its logo decal sit a few
 * millimetres apart and are displaced from near-identical positions by the same
 * amount, so the decal stays on the cloth.
 */
export function patchSail(shader: WebGLProgramParametersWithUniforms): void {
  shader.uniforms.uTime = sailUniforms.uTime
  shader.uniforms.uAmp = sailUniforms.uAmp
  shader.uniforms.uSide = sailUniforms.uSide
  shader.vertexShader = shader.vertexShader
    .replace(
      '#include <common>',
      `#include <common>
      attribute vec3 flutterColor;
      uniform float uTime;
      uniform float uAmp;
      uniform float uSide;`,
    )
    // A mirror turns every triangle inside out, so the face drawn is the one the
    // reflected winding says, and its lit normal is the reflected one reversed.
    .replace(
      '#include <beginnormal_vertex>',
      `#include <beginnormal_vertex>
      float flip = uSide < 0.0 ? -1.0 : 1.0;
      objectNormal = vec3(objectNormal.x, objectNormal.y * flip, objectNormal.z * flip);`,
    )
    .replace(
      '#include <begin_vertex>',
      `#include <begin_vertex>
      {
        float w = flutterColor.r;
        float ph = position.y * 2.3 + position.z * 1.7;
        float wave = 0.6 * sin(uTime * 6.0 + ph) + 0.4 * sin(uTime * 13.1 - ph * 1.9);
        // Along the athwartship axis rather than the normal, so the cloth and its logo
        // decal, whose normals differ, move by exactly the same amount.
        transformed.x += w * w * uAmp * wave;
        // Last, so the whole flutter swings across the centreline with the cloth.
        transformed.x *= uSide;
      }`,
    )
}

/** How far, in metres, the logo is drawn in front of the cloth it lies on. */
const DECAL_LIFT = 0.08

/**
 * `patchSail` for the logo. The decal is cut finer than the cloth under it, so where the
 * sail curves a flat facet of cloth stands centimetres proud of the decal, more than a
 * depth offset can buy back with the yacht this close. Each vertex is brought toward the
 * eye instead, along its own line of sight, so it wins the depth test without moving on screen.
 */
export function patchSailLogo(shader: WebGLProgramParametersWithUniforms): void {
  patchSail(shader)
  shader.vertexShader = shader.vertexShader.replace(
    '#include <project_vertex>',
    `#include <project_vertex>
      mvPosition.xyz *= 1.0 - ${DECAL_LIFT.toFixed(3)} / max(length(mvPosition.xyz), 1.0);
      gl_Position = projectionMatrix * mvPosition;`,
  )
}

const IDENTITY = new Matrix4()
const toRoot = new Matrix4()

/**
 * The mirror in `patchSail` is about x = 0, which is the yacht's centreline only
 * if the sail's vertices are in the yacht's frame. If the node carries a transform,
 * it is baked into the geometry once and the node reparented to the root. The
 * exporter may have quantised positions to integers under a node scale; those are
 * made floats first, because writing a transformed point back into an int array
 * would round it.
 */
export function bakeToRoot(mesh: Mesh, root: Object3D): void {
  root.updateMatrixWorld(true)
  toRoot.copy(root.matrixWorld).invert().multiply(mesh.matrixWorld)
  if (toRoot.equals(IDENTITY) && mesh.parent === root) return
  const geometry = mesh.geometry
  for (const name of ['position', 'normal']) {
    const a = geometry.getAttribute(name)
    if (!a || a.array instanceof Float32Array) continue
    const floats = new Float32Array(a.count * 3)
    for (let i = 0; i < a.count; i++) {
      floats[i * 3] = a.getX(i)
      floats[i * 3 + 1] = a.getY(i)
      floats[i * 3 + 2] = a.getZ(i)
    }
    geometry.setAttribute(name, new Float32BufferAttribute(floats, 3))
  }
  geometry.applyMatrix4(toRoot)
  root.add(mesh)
  mesh.position.set(0, 0, 0)
  mesh.quaternion.identity()
  mesh.scale.set(1, 1, 1)
  mesh.updateMatrix()
}

/**
 * A fallback for a decal exported with a flat flutter weight of 1, not the cloth's
 * field, so on its own it would shake at full amplitude on cloth that barely moves. This gives each
 * decal vertex the cloth's weight there, taken from the three nearest cloth
 * vertices, once at load. Both must already have had `moveFlutterAttribute` applied.
 */
export function matchFlutterWeights(decal: BufferGeometry, cloth: BufferGeometry[]): void {
  if (decal.userData.flutterMatched) return
  const pos = decal.getAttribute('position')
  const weights = decal.getAttribute('flutterColor')
  if (!weights) return
  // Baked weights are the normal case; only a decal that is still flat 1 needs the fallback.
  let flat = true
  for (let i = 0; i < weights.count && flat; i++) flat = weights.getX(i) === 1
  if (!flat) return
  const nearest = [
    { d: Infinity, w: 0 },
    { d: Infinity, w: 0 },
    { d: Infinity, w: 0 },
  ]
  for (let i = 0; i < pos.count; i++) {
    for (const n of nearest) n.d = Infinity
    for (const g of cloth) {
      const p = g.getAttribute('position')
      const c = g.getAttribute('flutterColor')
      if (!c) continue
      for (let j = 0; j < p.count; j++) {
        const dx = p.getX(j) - pos.getX(i)
        const dy = p.getY(j) - pos.getY(i)
        const dz = p.getZ(j) - pos.getZ(i)
        const d = dx * dx + dy * dy + dz * dz
        if (d >= nearest[2].d) continue
        nearest[2].d = d
        nearest[2].w = c.getX(j)
        nearest.sort((a, b) => a.d - b.d)
      }
    }
    let sum = 0
    let norm = 0
    for (const n of nearest) {
      if (n.d === Infinity) continue
      const k = 1 / (Math.sqrt(n.d) + 1e-4)
      sum += n.w * k
      norm += k
    }
    weights.setX(i, norm > 0 ? sum / norm : 0)
  }
  weights.needsUpdate = true
  decal.userData.flutterMatched = true
}
