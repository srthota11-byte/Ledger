import { useEffect, useRef } from 'react'

/** Keyboard entry, containment, Escape, and return focus for the existing modal UI. */
export function useDialog<T extends HTMLElement = HTMLDivElement>(open: boolean, onClose: () => void, blocked = false) {
  const dialog = useRef<T>(null)
  const actions = useRef({ onClose, blocked })
  useEffect(() => { actions.current = { onClose, blocked } }, [onClose, blocked])
  useEffect(() => {
    const element = dialog.current
    if (!open || !element) return
    const trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const focusable = () => Array.from(element.querySelectorAll<HTMLElement>(
      'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), a[href], [tabindex="0"]',
    )).filter(item => !item.hidden && getComputedStyle(item).display !== 'none')
      .sort((left, right) => left.compareDocumentPosition(right) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1)
    element.tabIndex = -1
    ;(focusable()[0] ?? element).focus()
    const hiddenSiblings: Array<{ element: HTMLElement; inert: boolean }> = []
    let branch: HTMLElement = element
    while (branch.parentElement && branch.parentElement !== document.body) {
      for (const sibling of Array.from(branch.parentElement.children)) {
        if (sibling !== branch && sibling instanceof HTMLElement) {
          hiddenSiblings.push({ element: sibling, inert: sibling.inert })
          sibling.inert = true
        }
      }
      branch = branch.parentElement
    }
    const keydown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault(); event.stopPropagation()
        if (!actions.current.blocked) actions.current.onClose()
      }
      if (event.key !== 'Tab') return
      const items = focusable()
      event.preventDefault()
      const index = items.indexOf(document.activeElement as HTMLElement)
      const next = index < 0 ? (event.shiftKey ? items.length - 1 : 0)
        : (index + (event.shiftKey ? -1 : 1) + items.length) % items.length
      ;(items[next] ?? element).focus()
    }
    document.addEventListener('keydown', keydown, true)
    return () => {
      document.removeEventListener('keydown', keydown, true)
      hiddenSiblings.forEach(item => { item.element.inert = item.inert })
      if (trigger?.isConnected && !trigger.matches(':disabled')) trigger.focus()
      else document.querySelector<HTMLElement>('nav button.active')?.focus()
    }
  }, [open])
  return dialog
}
