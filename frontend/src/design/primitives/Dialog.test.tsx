import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test } from 'vitest'
import { Button } from './Button'
import { Dialog } from './Dialog'

function Harness() {
  return (
    <>
      <button type="button">outside</button>
      <Dialog trigger={<Button>open</Button>} title="Rest?">
        <input aria-label="note" />
      </Dialog>
    </>
  )
}

describe('Dialog', () => {
  test('[NF-15] traps focus inside while open', async () => {
    const user = userEvent.setup()
    render(<Harness />)
    await user.click(screen.getByRole('button', { name: 'open' }))
    const dialog = screen.getByRole('dialog', { name: 'Rest?' })
    // modal: the page behind is hidden from assistive tech while the dialog is open
    expect(screen.queryByRole('button', { name: 'outside' })).not.toBeInTheDocument()

    for (let step = 0; step < 5; step += 1) {
      await user.tab()
      expect(dialog).toContainElement(document.activeElement as HTMLElement)
    }
    await user.tab({ shift: true })
    expect(dialog).toContainElement(document.activeElement as HTMLElement)
  })

  test('[NF-15] Escape closes and returns focus to the trigger', async () => {
    const user = userEvent.setup()
    render(<Harness />)
    const trigger = screen.getByRole('button', { name: 'open' })
    await user.click(trigger)
    expect(screen.getByRole('dialog')).toBeInTheDocument()

    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })

  test('[NF-15] the close button closes and returns focus as well', async () => {
    const user = userEvent.setup()
    render(<Harness />)
    const trigger = screen.getByRole('button', { name: 'open' })
    await user.click(trigger)
    await user.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })
})
