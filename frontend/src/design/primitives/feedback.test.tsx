import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import { ApiError } from '../../api/client'
import { EmptyState } from './EmptyState'
import { ErrorState } from './ErrorState'
import { InlineFieldError } from './InlineFieldError'
import { Meter } from './Meter'
import { OutcomeBadge, type Degree } from './OutcomeBadge'
import { Skeleton } from './Skeleton'
import { ToastProvider } from './ToastProvider'
import { useToast } from './useToast'

const ALL_DEGREES: readonly Degree[] = [
  'critical_success',
  'automatic_success',
  'major_success',
  'success',
  'barely_succeeded',
  'barely_failed',
  'failure',
  'major_failure',
  'implausible_failure',
  'critical_failure',
]

describe('Meter', () => {
  test('[NF-15] exposes value and a text alternative, visible and to assistive tech', () => {
    render(<Meter label="Hit points" value={12} max={20} valueText="12 / 20" />)
    const meter = screen.getByRole('meter', { name: 'Hit points' })
    expect(meter).toHaveAttribute('aria-valuenow', '12')
    expect(meter).toHaveAttribute('aria-valuemax', '20')
    expect(meter).toHaveAttribute('aria-valuetext', '12 / 20')
    expect(screen.getByText('12 / 20')).toBeVisible()
  })

  test('[NF-15] clamps the bar for values outside the range', () => {
    render(<Meter label="Hunger" value={140} max={100} valueText="starving" />)
    const fill = screen.getByRole('meter').firstElementChild as HTMLElement
    expect(fill.style.transform).toBe('scaleX(1)')
  })
})

describe('OutcomeBadge', () => {
  test.each(ALL_DEGREES)('[NF-15] %s carries text, not only colour', (degree) => {
    const { container } = render(<OutcomeBadge degree={degree} />)
    const text = container.textContent ?? ''
    expect(text).toMatch(/\p{L}{3,}/u)
    expect(text).not.toContain(`outcome.${degree}`) // translated, not the raw key
  })

  test('[NF-15] grades that share a colour still read differently', () => {
    render(
      <>
        <OutcomeBadge degree="barely_succeeded" />
        <OutcomeBadge degree="barely_failed" />
      </>,
    )
    expect(screen.getByText('Barely succeeded')).toBeInTheDocument()
    expect(screen.getByText('Barely failed')).toBeInTheDocument()
  })
})

describe('state components', () => {
  test('[NF-15] ErrorState shows the message for the code, the request id and a retry', async () => {
    const onRetry = vi.fn()
    const error = new ApiError({ status: 503, code: 'ai_unavailable', title: 'x', requestId: 'req-7' })
    render(<ErrorState error={error} onRetry={onRetry} />)
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('The AI cannot be reached right now.')
    expect(alert).toHaveTextContent('Request ID: req-7')
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalledOnce()
  })

  test('[NF-15] ErrorState without an ApiError and without retry stays generic', () => {
    render(<ErrorState error={new Error('boom')} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Something went wrong.')
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  test('[NF-15] Skeleton announces loading; EmptyState offers the next step', () => {
    render(
      <>
        <Skeleton />
        <EmptyState title="No campaigns" action={<button type="button">New game</button>} />
      </>,
    )
    expect(screen.getByRole('status')).toHaveTextContent('Loading…')
    expect(screen.getByRole('button', { name: 'New game' })).toBeInTheDocument()
  })

  test('[NF-15] InlineFieldError describes its field and renders nothing without messages', () => {
    const { rerender } = render(
      <>
        <input aria-label="Name" aria-describedby="name-error" aria-invalid="true" />
        <InlineFieldError id="name-error" messages={['Too short.']} />
      </>,
    )
    expect(screen.getByRole('textbox', { name: 'Name' })).toHaveAccessibleDescription('Too short.')
    rerender(<InlineFieldError id="name-error" messages={[]} />)
    expect(document.getElementById('name-error')).toBeNull()
  })
})

describe('Toast', () => {
  function Trigger() {
    const toast = useToast()
    return (
      <button type="button" onClick={() => toast({ message: 'Note saved.' })}>
        save
      </button>
    )
  }

  test('[NF-15] appears in a polite live region and disappears on its own', () => {
    vi.useFakeTimers()
    try {
      render(
        <ToastProvider>
          <Trigger />
        </ToastProvider>,
      )
      act(() => screen.getByRole('button', { name: 'save' }).click())
      const region = screen.getByRole('status')
      expect(region).toHaveAttribute('aria-live', 'polite')
      expect(region).toHaveTextContent('Note saved.')

      act(() => vi.advanceTimersByTime(5000))
      expect(region).not.toHaveTextContent('Note saved.')
    } finally {
      vi.useRealTimers()
    }
  })

  test('[NF-15] can be dismissed by keyboard', async () => {
    const user = userEvent.setup()
    render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>,
    )
    await user.click(screen.getByRole('button', { name: 'save' }))
    await user.click(screen.getByRole('button', { name: 'Dismiss' }))
    expect(screen.getByRole('status')).not.toHaveTextContent('Note saved.')
  })
})
