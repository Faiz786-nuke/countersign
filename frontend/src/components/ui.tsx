import { useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { standing, type Tone } from '../lib/format'
import type { Effect, PaymentSummary } from '../lib/types'

export function Tag({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span className="tag" data-tone={tone}>
      {children}
    </span>
  )
}

export function StandingTag({ payment }: { payment: Pick<PaymentSummary, 'case_status' | 'outcome'> }) {
  const { label, tone } = standing(payment)
  return <Tag tone={tone}>{label}</Tag>
}

export const EFFECTS: Record<Effect, { label: string; tone: Tone; help: string }> = {
  block: { label: 'Block', tone: 'block', help: 'Stop the payment and open a case.' },
  review: { label: 'Review', tone: 'review', help: 'Open a case for someone to decide.' },
  allow: { label: 'Allow', tone: 'clear', help: 'Let it through, even if the model or a review rule flags it.' },
}

export const EffectTag = ({ effect }: { effect: Effect }) => (
  <Tag tone={EFFECTS[effect].tone}>{EFFECTS[effect].label}</Tag>
)

interface FieldProps {
  label: string
  help?: ReactNode
  error?: string | undefined
  children: (props: { id: string; 'aria-describedby': string | undefined; 'aria-invalid': boolean }) => ReactNode
}

export function Field({ label, help, error, children }: FieldProps) {
  const id = useId()
  const note = error ?? help
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children({ id, 'aria-describedby': note ? `${id}-note` : undefined, 'aria-invalid': Boolean(error) })}
      {note && (
        <p id={`${id}-note`} className={error ? 'field-error' : 'field-help'}>
          {note}
        </p>
      )}
    </div>
  )
}

interface SegmentedProps<T extends string> {
  label: string
  value: T
  options: { value: T; label: string }[]
  onChange: (value: T) => void
}

/** A radio group drawn as joined buttons. Arrow keys come from the native radios. */
export function Segmented<T extends string>({ label, value, options, onChange }: SegmentedProps<T>) {
  const name = useId()
  return (
    <fieldset className="segmented">
      <legend className="visually-hidden">{label}</legend>
      {options.map((option) => (
        <label key={option.value}>
          <input
            type="radio"
            name={name}
            className="visually-hidden"
            checked={option.value === value}
            onChange={() => onChange(option.value)}
          />
          <span>{option.label}</span>
        </label>
      ))}
    </fieldset>
  )
}

interface DialogProps {
  label: string
  className?: string
  onClose: () => void
  children: ReactNode
}

/** The native dialog element: it traps focus, closes on Escape and gives focus back. */
export function Dialog({ label, className = '', onClose, children }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  // A layout effect, because its cleanup runs while the dialog is still in the page. Closing it after React has
  // removed it would lose the browser's record of where focus came from.
  useLayoutEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label={label}
      className={`dialog ${className}`}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onMouseDown={(event) => event.target === ref.current && onClose()}
    >
      <div className="dialog-body">{children}</div>
    </dialog>
  )
}

/** A chart with its numbers one click away, for anyone who would rather read them. */
export function ChartPanel({ title, note, chart, table }: { title: string; note?: ReactNode; chart: ReactNode; table: ReactNode }) {
  const [asTable, setAsTable] = useState(false)
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{title}</h2>
        <button type="button" className="button" aria-pressed={asTable} aria-label={`${title}: show as a table`} onClick={() => setAsTable(!asTable)}>
          {asTable ? 'Chart' : 'Table'}
        </button>
      </div>
      {note && <p className="muted">{note}</p>}
      {asTable ? <TableScroll label={title}>{table}</TableScroll> : chart}
    </section>
  )
}

/** A wide table that scrolls sideways on its own, reachable from the keyboard. */
export function TableScroll({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="table-scroll" role="region" aria-label={label} tabIndex={0}>
      {children}
    </div>
  )
}

export function Loading({ label }: { label: string }) {
  return (
    <p className="notice" role="status">
      {label}
    </p>
  )
}

export function Failed({ error, retry }: { error: Error; retry: () => void }) {
  return (
    <div className="notice" role="alert">
      <p>{error.message}</p>
      <button type="button" className="button" onClick={retry}>
        Try again
      </button>
    </div>
  )
}
