import { createContext, useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

const TOAST_DURATION_MS = 5000

export interface ToastInput {
  message: string
  tone?: 'success' | 'info'
}

interface ToastItem extends Required<ToastInput> {
  id: number
}

export const ToastContext = createContext<((toast: ToastInput) => void) | null>(null)

let nextId = 0

/** Subtle confirmation for actions without a visible result (frontend/AGENTS.md §7). */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<readonly ToastItem[]>([])
  const dismiss = useCallback((id: number) => setToasts((current) => current.filter((toast) => toast.id !== id)), [])
  const show = useCallback((toast: ToastInput) => {
    nextId += 1
    const item = { id: nextId, tone: 'info' as const, ...toast }
    setToasts((current) => [...current, item])
  }, [])
  const value = useMemo(() => show, [show])

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div role="status" aria-live="polite" className="fixed right-4 bottom-4 left-4 z-50 flex flex-col items-end gap-2">
        {toasts.map((toast) => (
          <Toast key={toast.id} toast={toast} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  )
}

function Toast({ toast, onDismiss }: { toast: ToastItem; onDismiss: (id: number) => void }) {
  const { t } = useTranslation()
  useEffect(() => {
    const timer = setTimeout(() => onDismiss(toast.id), TOAST_DURATION_MS)
    return () => clearTimeout(timer)
  }, [toast.id, onDismiss])
  const tone = toast.tone === 'success' ? 'border-status-success' : 'border-status-info'
  return (
    <div
      className={`effect-text-message flex max-w-sm items-center gap-3 rounded-md border-l-4 bg-surface-raised py-2 pr-2 pl-4 text-text-primary shadow-overlay ${tone}`}
    >
      <p className="flex-1">{toast.message}</p>
      <button
        type="button"
        onClick={() => onDismiss(toast.id)}
        aria-label={t('ui.dismiss')}
        className="min-h-11 min-w-11 rounded-sm text-text-muted hover:text-text-primary"
      >
        <span aria-hidden="true">×</span>
      </button>
    </div>
  )
}
