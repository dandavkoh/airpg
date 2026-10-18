interface InlineFieldErrorProps {
  /** Referenced by the field's `aria-describedby`. */
  id: string
  /** Translated messages for this field (from the 422 format); nothing renders when empty. */
  messages: readonly string[]
}

export function InlineFieldError({ id, messages }: InlineFieldErrorProps) {
  if (messages.length === 0) return null
  return (
    <p id={id} className="mt-1 flex items-start gap-1.5 text-sm text-status-danger">
      <span aria-hidden="true">⚠</span>
      <span>{messages.join(' ')}</span>
    </p>
  )
}
