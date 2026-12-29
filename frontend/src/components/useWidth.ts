import { useLayoutEffect, useRef, useState } from 'react'

/** The element's width in pixels, so charts can draw at real size and keep their text readable. */
export function useWidth(initial = 640) {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(initial)
  useLayoutEffect(() => {
    const element = ref.current
    if (!element || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => entry && setWidth(Math.max(260, entry.contentRect.width)))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return [ref, width] as const
}

/** Round axis steps: 1, 2 or 5 times a power of ten. */
export function ticks(max: number, count = 4): number[] {
  const rough = Math.max(1, max) / count
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = Math.max(1, ([1, 2, 5, 10].find((m) => m * power >= rough) ?? 10) * power)
  const top = Math.ceil(Math.max(1, max) / step)
  return Array.from({ length: top + 1 }, (_, i) => i * step)
}
