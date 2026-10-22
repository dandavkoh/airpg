import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { DiceRoll } from './DiceRoll'

const ROLL_MS = 2300

function mockReducedMotion(reduce: boolean) {
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: reduce && query.includes('reduce'), media: query }))
}

describe('DiceRoll', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'performance', 'setTimeout'] })
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  test('a thrown die is decorative, lands on the given value and then names the outcome', () => {
    mockReducedMotion(false)
    const onLanded = vi.fn()
    render(<DiceRoll die={20} degree="critical_success" onLanded={onLanded} onDismiss={vi.fn()} />)
    const overlay = document.body.querySelector('.dice-roll')
    expect(overlay).toHaveAttribute('aria-hidden', 'true')
    expect(overlay).toHaveClass('pointer-events-none')
    expect(onLanded).not.toHaveBeenCalled()
    expect(screen.queryByText('Critical success')).toBeNull()

    act(() => vi.advanceTimersByTime(ROLL_MS + 100))

    expect(onLanded).toHaveBeenCalledTimes(1)
    expect(overlay).toHaveClass('dice-roll-landed')
    expect(screen.getByText('Critical success')).toBeInTheDocument()
    const numbers = [...document.body.querySelectorAll('.dice-roll-number')].map((node) => node.textContent)
    expect(numbers).toContain('20')
  })

  test('shows what is rolled for, the DC and what each grade needs; on landing the reached grade and the sum', () => {
    mockReducedMotion(false)
    const check = {
      check: 'stealth',
      label: 'Stealth',
      dc: 16,
      skill: 4,
      attribute_bonus: 2,
      circumstance: -1,
      total: 14,
      grades: [
        { degree: 'barely_succeeded', total: 16 },
        { degree: 'success', total: 19 },
        { degree: 'major_success', total: 26 },
        { degree: 'critical_success', total: 36, die_at_least: 16 },
      ] as const,
    }
    render(<DiceRoll die={9} check={{ ...check, grades: [...check.grades] }} degree="success" onDismiss={vi.fn()} />)
    expect(screen.getByText('Stealth')).toBeInTheDocument()
    expect(screen.getByText('DC 16')).toBeInTheDocument()
    expect(screen.getByText('✦ 36+')).toBeInTheDocument()
    expect(screen.getByText('d20 ≥ 16')).toBeInTheDocument()
    expect(screen.queryByText('= 14')).toBeNull()

    act(() => vi.advanceTimersByTime(ROLL_MS + 100))

    expect(screen.getByText('✓ 19+').closest('li')).toHaveClass('dice-roll-reached')
    expect(screen.getByText('✦ 36+').closest('li')).not.toHaveClass('dice-roll-reached')
    for (const part of ['d20 9', '+4 skill', '+2 attribute', '-1 circumstances', '= 14']) {
      expect(screen.getByText(part)).toBeInTheDocument()
    }
  })

  test('an opposed roll shows the total to beat; without a label it falls back to the id', () => {
    mockReducedMotion(false)
    render(<DiceRoll die={12} check={{ check: 'persuasion', dc: null, opponent_total: 18, total: 18 }} onDismiss={vi.fn()} />)
    expect(screen.getByText('persuasion')).toBeInTheDocument()
    expect(screen.getByText('Beat 18')).toBeInTheDocument()
  })

  test('a search hides the opponent: no number to beat is shown', () => {
    mockReducedMotion(false)
    render(<DiceRoll die={12} check={{ check: null, label: null, dc: null, opponent_total: null, total: 18, grades: [] }} onDismiss={vi.fn()} />)
    expect(screen.getByText('Check')).toBeInTheDocument()
    expect(screen.getByText('Opposed roll')).toBeInTheDocument()
    expect(screen.queryByRole('list')).toBeNull()
  })

  test('the result stays until the player continues: by the button (focused) or Esc, never by itself', () => {
    mockReducedMotion(false)
    const onDismiss = vi.fn()
    render(<DiceRoll die={14} degree="success" onDismiss={onDismiss} />)
    expect(screen.queryByRole('button', { name: 'Continue' })).toBeNull()

    act(() => vi.advanceTimersByTime(ROLL_MS + 60_000))

    expect(document.body.querySelector('.dice-roll')).not.toBeNull()
    const proceed = screen.getByRole('button', { name: 'Continue' })
    expect(proceed).toHaveFocus()
    fireEvent.click(proceed)
    expect(onDismiss).toHaveBeenCalledTimes(1)
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(onDismiss).toHaveBeenCalledTimes(2)
  })

  test('under prefers-reduced-motion nothing is thrown and the result counts as landed at once', () => {
    mockReducedMotion(true)
    const onLanded = vi.fn()
    render(<DiceRoll die={7} degree="failure" onLanded={onLanded} onDismiss={vi.fn()} />)
    expect(document.body.querySelector('.dice-roll')).toBeNull()
    expect(onLanded).toHaveBeenCalledTimes(1)
  })
})
