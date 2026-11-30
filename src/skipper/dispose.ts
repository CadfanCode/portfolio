import type { Material, Mesh, Object3D, SkinnedMesh, Texture } from 'three'

/** The materials of a mesh, whether it has one or a list. */
export function materialsOf(mesh: Mesh): Material[] {
  return Array.isArray(mesh.material) ? mesh.material : [mesh.material]
}

/** Every texture a material holds, whatever slot it is in. */
export function texturesOf(material: Material): Texture[] {
  const found: Texture[] = []
  for (const value of Object.values(material)) {
    if (value && (value as Texture).isTexture) found.push(value as Texture)
  }
  return found
}

/**
 * Frees everything under `root` that three.js put on the GPU: geometries,
 * materials, their textures and any skeleton's bone texture. A cloned material
 * shares its textures with the original, and disposing one twice is harmless, so
 * nothing is deduplicated here.
 */
export function disposeTree(root: Object3D): void {
  root.traverse((o) => {
    const mesh = o as Mesh
    if (!mesh.isMesh) return
    mesh.geometry.dispose()
    for (const m of materialsOf(mesh)) {
      for (const t of texturesOf(m)) t.dispose()
      m.dispose()
    }
    ;(mesh as SkinnedMesh).skeleton?.dispose()
  })
}
