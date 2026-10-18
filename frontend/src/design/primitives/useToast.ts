import { useContext } from 'react'
import { ToastContext, type ToastInput } from './ToastProvider'

export function useToast(): (toast: ToastInput) => void {
  const show = useContext(ToastContext)
  if (!show) throw new Error('useToast needs a <ToastProvider>')
  return show
}
