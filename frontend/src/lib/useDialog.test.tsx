import { useState } from 'react'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { ImportModal } from '../import/ImportModal'

afterEach(cleanup)

it('enters the import dialog, traps Tab, closes with Escape, and restores the trigger', () => {
  function Harness() {
    const [open, setOpen] = useState(false)
    return <><button onClick={() => setOpen(true)}>Import CSV</button>{open && <ImportModal onClose={() => setOpen(false)} onImported={() => setOpen(false)}/>}</>
  }
  render(<Harness/> )
  const trigger = screen.getByRole('button', { name: 'Import CSV' })
  trigger.focus(); fireEvent.click(trigger)
  const close = screen.getByRole('button', { name: 'Close' })
  const cancel = screen.getByRole('button', { name: 'Cancel' })
  expect(close).toHaveFocus()
  fireEvent.keyDown(close, { key: 'Tab' })
  expect(screen.getByLabelText(/Choose a CSV export/)).toHaveFocus()
  close.focus()
  fireEvent.keyDown(close, { key: 'Tab', shiftKey: true })
  expect(cancel).toHaveFocus()
  fireEvent.keyDown(cancel, { key: 'Tab' })
  expect(close).toHaveFocus()
  fireEvent.keyDown(close, { key: 'Escape' })
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(trigger).toHaveFocus()
})
