import { useLayoutEffect, useRef, useState } from 'react'

/** Space below the element: the main area's bottom padding (`py-8` in AppShell). */
const BOTTOM_GAP_PX = 32

/**
 * Height that lets an element end at the bottom of the viewport, so the story scrolls inside it and
 * input plus newest paragraph stay visible without scrolling the page (frontend/AGENTS.md §9).
 */
export function useFitViewport<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [top, setTop] = useState(0)
  useLayoutEffect(() => {
    const measure = () => {
      if (ref.current) setTop(ref.current.getBoundingClientRect().top + window.scrollY)
    }
    measure()
    window.addEventListener('resize', measure)
    // the AI banner or a wrapping header may appear later and push the element down
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure)
    observer?.observe(document.body)
    return () => {
      window.removeEventListener('resize', measure)
      observer?.disconnect()
    }
  }, [])
  return [ref, { height: `calc(100dvh - ${top + BOTTOM_GAP_PX}px)` }] as const
}
