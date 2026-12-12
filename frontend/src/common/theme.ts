import { useCallback, useSyncExternalStore } from 'react'

/**
 * Light or dark. The choice is kept in this browser; without one, the system setting decides.
 * index.html applies the same rule before the first paint, so the page never flashes in the wrong colours.
 */
export type ThemeMode = 'light' | 'dark'

const KEY = 'lv.theme'
const listeners = new Set<() => void>()

function stored(): ThemeMode | null {
  try {
    const value = localStorage.getItem(KEY)
    return value === 'light' || value === 'dark' ? value : null
  } catch {
    return null // storage can be blocked; the system setting still works
  }
}

function current(): ThemeMode {
  return (document.documentElement.dataset.ixColorSchema as ThemeMode | undefined) ??
    stored() ??
    (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark')
}

export function setTheme(mode: ThemeMode) {
  document.documentElement.dataset.ixColorSchema = mode
  try {
    localStorage.setItem(KEY, mode)
  } catch {
    // not kept for next time, but applied now
  }
  listeners.forEach((listener) => listener())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function useTheme() {
  const theme = useSyncExternalStore(subscribe, current)
  const toggle = useCallback(() => setTheme(current() === 'dark' ? 'light' : 'dark'), [])
  return { theme, toggle }
}
