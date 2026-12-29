import { createContext, use, useCallback, useRef, useState, type ReactNode } from 'react'

interface Toast {
  id: number
  message: string
  action?: { label: string; run: () => void } | undefined
}
type Show = (message: string, action?: Toast['action']) => void

const ToastContext = createContext<Show>(() => {})
export const useToast = () => use(ToastContext)

const LIFETIME = 7000

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const next = useRef(1)
  const dismiss = useCallback((id: number) => setToasts((all) => all.filter((t) => t.id !== id)), [])
  const show = useCallback<Show>(
    (message, action) => {
      const id = next.current++
      setToasts((all) => [...all.slice(-2), { id, message, action }])
      setTimeout(() => dismiss(id), LIFETIME)
    },
    [dismiss],
  )
  return (
    <ToastContext value={show}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((toast) => (
          <div key={toast.id} className="toast">
            <span>{toast.message}</span>
            {toast.action && (
              <button
                type="button"
                onClick={() => {
                  toast.action?.run()
                  dismiss(toast.id)
                }}
              >
                {toast.action.label}
              </button>
            )}
          </div>
        ))}
      </div>
    </ToastContext>
  )
}
