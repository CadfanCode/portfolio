import { FrontSide, MeshBasicMaterial, Quaternion } from 'three'
import type { Group, Material, Mesh, Object3D } from 'three'
import { materialsOf } from './dispose'
import { ditherFade } from './ditherFade'
import { bakeToRoot, matchFlutterWeights, moveFlutterAttribute, patchSail, patchSailLogo } from './sailMaterial'
import type { YachtParts } from './Yacht'

// Draws before the sea (render order 0), so the sea's depth test is made against
// the hull and, through the lid, against the cockpit's opening.
const YACHT_ORDER = -3
const LID_ORDER = -2

/** Materials already patched, so a render retried over a half-prepared graph does not patch twice. */
const prepared = new WeakSet<Material>()
const sailClones = new WeakSet<Material>()

/** Which of the app's parts a node belongs to, by the authored name or any ancestor's. */
function kindOf(o: Object3D, root: Object3D): 'sail' | 'lid' | 'wheel' | 'solid' {
  for (let n: Object3D | null = o; n && n !== root; n = n.parent) {
    const name = n.name.toLowerCase()
    if (name.startsWith('mainsail') || name.startsWith('jib') || name.startsWith('sails')) return 'sail'
    if (name.startsWith('mask_lid')) return 'lid'
    if (name.startsWith('wheel')) return 'wheel'
  }
  return 'solid'
}

/**
 * Readies the loaded yacht for the scene: render order, no raycasting, fade and
 * flutter shaders, a depth-only lid. Idempotent, because the loader hands back the
 * same cached graph to a StrictMode remount.
 */
export function prepareYacht(root: Group): YachtParts {
  const cached = root.userData.skipperParts as YachtParts | undefined
  if (cached) return cached
  // Original material to the one the mesh now uses: meshes share materials, and so must their patched copies.
  const patchedOf = new Map<Material, Material>()
  let wheel: Object3D | null = null
  let lid: Object3D | null = null
  let boom: Object3D | null = null

  // Collected first: baking a sail reparents it, and a traversal must not have its tree moved under it.
  const nodes: Object3D[] = []
  root.traverse((o) => nodes.push(o))
  for (const o of nodes) {
    const name = o.name.toLowerCase()
    if (!wheel && name.startsWith('wheel')) wheel = o
    if (!lid && name.startsWith('mask_lid')) lid = o
    if (!boom && name.startsWith('boom')) boom = o
    const mesh = o as Mesh
    if (!mesh.isMesh) continue
    // `raycast` on a parent group does not reach its children, so each mesh opts out.
    mesh.raycast = () => {}
    mesh.castShadow = false
    mesh.receiveShadow = false
    mesh.frustumCulled = false
    // Remembered, because baking a sail moves it out from under the node that names it.
    const kind = (mesh.userData.skipperKind ??= kindOf(mesh, root)) as ReturnType<typeof kindOf>
    mesh.renderOrder = kind === 'lid' ? LID_ORDER : YACHT_ORDER

    if (kind === 'lid') {
      if (!(mesh.material instanceof MeshBasicMaterial && !mesh.material.colorWrite)) {
        mesh.material = new MeshBasicMaterial({ colorWrite: false })
      }
      continue
    }
    if (kind === 'sail') {
      bakeToRoot(mesh, root)
      moveFlutterAttribute(mesh.geometry)
    }
    const patched = materialsOf(mesh).map((m) => {
      const seen = patchedOf.get(m)
      if (seen) return seen
      // Already done by an earlier, abandoned attempt at this same graph.
      if (kind === 'sail' ? sailClones.has(m) : prepared.has(m)) return m
      // The logo's material is shared with the hull panels, and only the sail's copy may drop vertex colours.
      const mat = kind === 'sail' ? m.clone() : m
      const logo = m.name.toLowerCase().includes('logo') || mesh.name.toLowerCase().includes('logo')
      if (kind === 'sail') {
        ;(mat as Material & { vertexColors: boolean }).vertexColors = false
        // Each face of the sail is seen from its own side only; the mirrored tack relies on it.
        mat.side = FrontSide
        // The decal sits a few millimetres off the cloth, and the tack's mirror squeezes that gap
        // toward nothing, so it wins the depth test by offset instead of by distance.
        if (logo) {
          mat.polygonOffset = true
          mat.polygonOffsetFactor = -4
          mat.polygonOffsetUnits = -8
        }
        ditherFade(mat, logo ? 'sail-logo' : 'sail', logo ? patchSailLogo : patchSail)
      } else {
        ditherFade(mat, logo ? 'logo' : 'solid')
      }
      // A blended decal still has to write depth, or the sky behind it paints over the logo.
      if (mat.transparent) mat.depthWrite = true
      patchedOf.set(m, mat)
      ;(kind === 'sail' ? sailClones : prepared).add(mat)
      return mat
    })
    mesh.material = Array.isArray(mesh.material) ? patched : patched[0]
  }

  const sails = nodes.filter((o) => (o as Mesh).isMesh && o.userData.skipperKind === 'sail') as Mesh[]
  const isDecal = (m: Mesh) => materialsOf(m).some((x) => x.name.toLowerCase().includes('logo'))
  const cloth = sails.filter((m) => !isDecal(m)).map((m) => m.geometry)
  for (const m of sails) if (isDecal(m)) matchFlutterWeights(m.geometry, cloth)

  const w = wheel as Object3D | null
  const parts: YachtParts = { root, wheel: w, wheelBase: w ? w.quaternion.clone() : new Quaternion(), lid, boom }
  root.userData.skipperParts = parts
  return parts
}

