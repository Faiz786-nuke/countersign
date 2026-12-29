import { useSyncExternalStore } from 'react'
import { flushSync } from 'react-dom'

export type Theme = 'light' | 'dark'

const root = document.documentElement
const listeners = new Set<() => void>()
const current = (): Theme => (root.dataset.theme === 'dark' ? 'dark' : 'light')

function apply(theme: Theme) {
  root.dataset.theme = theme
  for (const notify of listeners) notify()
}

function saved(): string | null {
  try {
    return localStorage.getItem('theme')
  } catch {
    return null
  }
}

// Until someone picks a theme, follow the system while the page is open.
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (event) => {
  if (!saved()) apply(event.matches ? 'dark' : 'light')
})

export function useTheme(): Theme {
  return useSyncExternalStore((notify) => {
    listeners.add(notify)
    return () => listeners.delete(notify)
  }, current)
}

/** Switch theme, spreading the new one in a circle from `origin` where the browser can. */
export function toggleTheme(origin?: Element | null) {
  const next: Theme = current() === 'dark' ? 'light' : 'dark'
  try {
    localStorage.setItem('theme', next)
  } catch {
    /* the choice lasts until the page is closed */
  }
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (still || !('startViewTransition' in document)) {
    apply(next)
    return
  }
  const box = origin?.getBoundingClientRect()
  const x = box ? box.left + box.width / 2 : window.innerWidth / 2
  const y = box ? box.top + box.height / 2 : 0
  const reach = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y))
  root.style.setProperty('--lamp-x', `${x}px`)
  root.style.setProperty('--lamp-y', `${y}px`)
  root.style.setProperty('--lamp-reach', `${reach}px`)
  document.startViewTransition(() => flushSync(() => apply(next)))
}
