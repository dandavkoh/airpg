import { forwardRef, type ButtonHTMLAttributes } from 'react'

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger'

const VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-accent-action text-text-on-accent shadow-raised hover:bg-accent-action-hover',
  secondary: 'border border-border-strong bg-surface-raised text-text-primary hover:border-accent-action',
  ghost: 'text-text-primary hover:bg-surface-raised',
  danger: 'border border-status-danger bg-surface-raised text-status-danger hover:bg-surface-sunken',
}

/** Button look for elements that are not buttons, e.g. a router link to the next screen. */
export const buttonClass = (variant: ButtonVariant = 'primary', className = ''): string =>
  `inline-flex min-h-11 items-center justify-center gap-2 rounded-md px-4 font-ui font-semibold transition-colors duration-(--motion-fast) ease-standard active:translate-y-px disabled:cursor-not-allowed disabled:opacity-60 ${VARIANTS[variant]} ${className}`

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
}

/** 44 px touch target (frontend/AGENTS.md §9); forwards its ref so Radix triggers can use it. */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'primary', type = 'button', className = '', ...props },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      className={buttonClass(variant, className)}
      {...props}
    />
  )
})
