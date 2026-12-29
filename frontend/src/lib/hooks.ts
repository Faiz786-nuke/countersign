import { useEffect, useState } from 'react'

export function useDebounced<T>(value: T, delay = 200): T {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return settled
}

export function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const media = window.matchMedia(query)
    const update = () => setMatches(media.matches)
    update()
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [query])
  return matches
}

export function useTitle(title: string) {
  useEffect(() => {
    document.title = `${title} · Countersign`
  }, [title])
}

/** Single-key shortcuts. Ignored while typing, with a dialog open, or with a modifier held. */
export function useShortcuts(keys: Record<string, () => void>) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target instanceof Element ? event.target : document.body
      if (event.metaKey || event.ctrlKey || event.altKey || event.repeat) return
      if (target.closest('input, textarea, select, [contenteditable]') || document.querySelector('dialog[open]')) return
      const action = keys[event.key.toLowerCase()]
      if (action) {
        event.preventDefault()
        action()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [keys])
}
