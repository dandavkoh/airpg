import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test } from 'vitest'
import { Tabs } from './Tabs'

const items = [
  { value: 'a', label: 'Attributes', content: <p>panel a</p> },
  { value: 'b', label: 'Equipment', content: <p>panel b</p> },
  { value: 'c', label: 'Notes', content: <p>panel c</p> },
]

describe('Tabs', () => {
  test('[NF-15] arrow keys move between tabs and wrap around', async () => {
    const user = userEvent.setup()
    render(<Tabs label="Sections" items={items} />)
    expect(screen.getByRole('tablist', { name: 'Sections' })).toBeInTheDocument()

    await user.tab()
    expect(screen.getByRole('tab', { name: 'Attributes' })).toHaveFocus()

    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Equipment' })).toHaveFocus()
    expect(screen.getByRole('tab', { name: 'Equipment' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tabpanel')).toHaveTextContent('panel b')

    await user.keyboard('{ArrowRight}{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Attributes' })).toHaveFocus()

    await user.keyboard('{ArrowLeft}')
    expect(screen.getByRole('tab', { name: 'Notes' })).toHaveFocus()
    expect(screen.getByRole('tabpanel')).toHaveTextContent('panel c')
  })

  test('[NF-15] Tab leaves the tab list for the active panel', async () => {
    const user = userEvent.setup()
    render(<Tabs label="Sections" items={items} />)
    await user.tab()
    await user.tab()
    expect(screen.getByRole('tabpanel')).toHaveFocus()
  })
})
