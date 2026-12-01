import { useSceneStore } from '../state/useSceneStore'

type Scene = ReturnType<typeof useSceneStore.getState>

/**
 * True while the visitor is settled on deck or at the outside view with nothing
 * open: anywhere the yacht alongside can be seen and its skipper answered.
 */
export const isAttending = (s: Scene): boolean =>
  s.intro === 'done' && s.scene !== 'cabin' && !s.isTransitioning && s.focus === null && s.activeExhibitId === null

/** `isAttending` as a React subscription, for the bubble and the banner. */
export const useAttending = (): boolean => useSceneStore(isAttending)
