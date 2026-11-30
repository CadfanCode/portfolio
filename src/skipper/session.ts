const KEY = 'skepparklar-skipper:seen'

/**
 * Once-per-session gate. Storage is passed as a getter because merely touching
 * `sessionStorage` throws in some privacy modes; on failure the flag lives in memory.
 */
export function makeSession(getStorage: () => Storage): { seen(): boolean; mark(): void } {
  let memory = false
  return {
    seen() {
      if (memory) return true
      try {
        return getStorage().getItem(KEY) === '1'
      } catch {
        return false
      }
    },
    mark() {
      memory = true
      try {
        getStorage().setItem(KEY, '1')
      } catch {
        // Blocked storage: the in-memory flag still covers this page load.
      }
    },
  }
}
