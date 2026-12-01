/**
 * Where the loading bar stands before and after the boat's download. Apart from
 * `bootProgress.ts` because the build reads them too, to write the script in the page
 * that draws that stretch (`plugins/preloadBoat.ts`).
 */
/** The page is up. The CSS creep in `index.html` ends here. */
export const BOOT_START = 0.03
/** The boat's file is down. */
export const BOOT_BOAT = 0.55
