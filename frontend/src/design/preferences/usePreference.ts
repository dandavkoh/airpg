import { useCallback, useSyncExternalStore } from 'react'

/** UI switches kept in `localStorage` (frontend/AGENTS.md §6); never relevant to the game. */
export type Preference = 'completion-sound' | 'debug-details'

const CHANGED = 'preference-changed'

function read(key: Preference): boolean {
  try {
    return localStorage.getItem(key) === 'on'
  } catch {
    return false // storage blocked: every switch stays off
  }
}

function subscribe(notify: () => void) {
  window.addEventListener('storage', notify)
  window.addEventListener(CHANGED, notify)
  return () => {
    window.removeEventListener('storage', notify)
    window.removeEventListener(CHANGED, notify)
  }
}

/** An on/off preference, off by default; every component using it follows a change at once. */
export function usePreference(key: Preference): [boolean, (on: boolean) => void] {
  const value = useSyncExternalStore(subscribe, () => read(key))
  const set = useCallback(
    (on: boolean) => {
      try {
        if (on) localStorage.setItem(key, 'on')
        else localStorage.removeItem(key)
      } catch {
        // storage blocked: the switch cannot be kept
      }
      window.dispatchEvent(new Event(CHANGED))
    },
    [key],
  )
  return [value, set]
}
