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
 * The vertex half of the flutter: cloth pushed along its own normal by two
 * out-of-step sines, weighted by `flutterColor.r`. Both faces of a sail sit a few
 * millimetres apart and are displaced from near-identical positions, so they
 * move together and the logo decal stays on the cloth.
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
        transformed += normal * (w * w * uAmp * wave);
        // Last, so the whole flutter swings across the centreline with the cloth.
        transformed.x *= uSide;
      }`,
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
