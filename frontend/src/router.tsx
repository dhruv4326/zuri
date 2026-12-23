import { useEffect, useSyncExternalStore, type AnchorHTMLAttributes } from 'react'

// Set while a form has unsaved changes. Every way of leaving the page asks first.
let unsaved = false
let current = location.pathname
const listeners = new Set<() => void>()

const mayLeave = () => !unsaved || confirm('Leave without saving your changes?')

function show(path: string) {
  unsaved = false
  current = path
  scrollTo(0, 0)
  listeners.forEach((listener) => listener())
}

/** `saved` skips the question, for when the work was just stored or deleted. False if the person chose to stay. */
export function navigate(path: string, saved = false): boolean {
  if (!saved && !mayLeave()) return false
  history.pushState(null, '', path)
  show(path)
  return true
}

addEventListener('popstate', () => {
  if (location.pathname === current) return
  if (mayLeave()) show(location.pathname)
  else history.pushState(null, '', current)
})
addEventListener('beforeunload', (event) => {
  if (unsaved) event.preventDefault()
})

export function usePath() {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    () => current,
  )
}

export function useUnsaved(value: boolean) {
  useEffect(() => {
    unsaved = value
    return () => {
      unsaved = false
    }
  }, [value])
}

export function Link({ href, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  return (
    <a
      {...props}
      href={href}
      onClick={(event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return // open in a new tab as usual
        event.preventDefault()
        navigate(href)
      }}
    />
  )
}
