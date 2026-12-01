import { useSceneStore } from '../state/useSceneStore'

/**
 * True while the visitor is settled at the cockpit with nothing open: the
 * same condition `SkipperMount` feeds the machine each frame, as a React
 * subscription for the bubble and the banner.
 */
export const useCockpitIdle = (): boolean =>
  useSceneStore(
    (s) => s.intro === 'done' && s.scene === 'cockpit' && !s.isTransitioning && s.focus === null && s.activeExhibitId === null,
  )
