import { useId } from 'react'

export type MeterTone = 'action' | 'success' | 'danger' | 'warning' | 'info' | 'ai'

const FILL: Record<MeterTone, string> = {
  action: 'bg-accent-action',
  success: 'bg-status-success',
  danger: 'bg-status-danger',
  warning: 'bg-status-warning',
  info: 'bg-status-info',
  ai: 'bg-accent-ai',
}

interface MeterProps {
  label: string
  value: number
  min?: number
  max: number
  /** Text alternative, visible and announced, e.g. "12 / 20" or "noticeably hungry". */
  valueText: string
  tone?: MeterTone
}

/** Bar for HP, needs and other pools. The value is always readable as text, not only as a bar. */
export function Meter({ label, value, min = 0, max, valueText, tone = 'action' }: MeterProps) {
  const labelId = useId()
  const share = max > min ? Math.min(1, Math.max(0, (value - min) / (max - min))) : 0
  return (
    <div className="font-ui">
      <div className="mb-1 flex items-baseline justify-between gap-3 text-sm">
        <span id={labelId} className="text-text-primary">
          {label}
        </span>
        <span className="text-text-muted">{valueText}</span>
      </div>
      <div
        role="meter"
        aria-labelledby={labelId}
        aria-valuenow={value}
        aria-valuemin={min}
        aria-valuemax={max}
        aria-valuetext={valueText}
        className="h-2.5 overflow-hidden rounded-sm border border-border-subtle bg-surface-sunken"
      >
        <div
          className={`h-full origin-left transition-transform duration-(--motion-base) ease-standard ${FILL[tone]}`}
          style={{ transform: `scaleX(${share})` }}
        />
      </div>
    </div>
  )
}
