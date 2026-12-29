import { useMutation } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { Link } from 'react-router'
import { TableScroll } from '../components/ui'
import { expectOwnAlert } from '../lib/alerts'
import { api } from '../lib/api'
import { formatNumber } from '../lib/format'
import { useRefresh } from '../lib/refresh'

const SAMPLE = [
  'id,amount,channel,payment_mode,gateway_bank,browser,payer_id,occurred_at',
  'DEMO-1,249.00,web,0,6,12,,2026-01-05 14:10:00',
  'DEMO-2,1800000,mobile,10,6,2766,payer-88,2026-01-05 02:41:00',
  'DEMO-3,9400,mobile,2,6,2766,payer-88,2026-01-05 02:49:00',
  'DEMO-4,not a number,web,0,6,12,,2026-01-05 15:00:00',
].join('\n')

const COLUMNS: { name: string; also: string; holds: string }[] = [
  { name: 'id', also: 'transaction_id', holds: 'Your reference. Letters, digits and . _ : -' },
  { name: 'amount', also: 'transaction_amount', holds: 'Rupees, up to two decimals' },
  { name: 'channel', also: 'transaction_channel', holds: 'web, mobile or other' },
  { name: 'payment_mode', also: 'transaction_payment_mode_anonymous', holds: 'Whole number' },
  { name: 'gateway_bank', also: 'payment_gateway_bank_anonymous', holds: 'Whole number' },
  { name: 'browser', also: 'payer_browser_anonymous', holds: 'Whole number' },
  { name: 'payer_id', also: 'payer_email_anonymous', holds: 'Optional. Lets rules spot bursts.' },
  { name: 'payee_id', also: 'payee_id_anonymous', holds: 'Optional' },
  { name: 'occurred_at', also: 'transaction_date', holds: 'Optional. Local time unless it has a zone.' },
]

export function ImportCsv() {
  const refresh = useRefresh()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const upload = useMutation({
    mutationFn: api.importCsv,
    onSuccess: () => {
      expectOwnAlert()
      refresh()
    },
  })
  const take = (file: File | undefined) => file && !upload.isPending && upload.mutate(file)
  const result = upload.data

  return (
    <div className="import">
      <div
        className="dropzone"
        data-over={over}
        onDragOver={(event) => {
          event.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(event) => {
          event.preventDefault()
          setOver(false)
          take(event.dataTransfer.files[0])
        }}
      >
        <p>{upload.isPending ? `Checking ${upload.variables.name}` : 'Drop a CSV file here'}</p>
        <button
          type="button"
          className="button button-primary"
          disabled={upload.isPending}
          onClick={() => input.current?.click()}
        >
          Choose a file
        </button>
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          hidden
          onChange={(event) => {
            take(event.target.files?.[0])
            event.target.value = ''
          }}
        />
        <p className="muted">
          Up to 5,000 payments. Each row is scored and recorded.{' '}
          <button
            type="button"
            className="link"
            disabled={upload.isPending}
            onClick={() => take(new File([SAMPLE], 'sample.csv', { type: 'text/csv' }))}
          >
            Try the sample file
          </button>
        </p>
      </div>

      {upload.isError && (
        <p className="notice" role="alert">
          {upload.error.message}
        </p>
      )}
      {result && (
        <section className="panel" role="status">
          <h2>
            {formatNumber(result.accepted)} recorded
            {result.rejected > 0 && `, ${formatNumber(result.rejected)} rejected`}
          </h2>
          <p>
            {formatNumber(result.blocked)} blocked, {formatNumber(result.review)} sent to review,{' '}
            {formatNumber(result.passed)} passed.{' '}
            {result.blocked + result.review > 0 && <Link to="/?sort=newest">See them in the queue</Link>}
          </p>
          {result.problems.length > 0 && (
            <>
              <h3>Rows that need fixing</h3>
              <table>
                <thead>
                  <tr>
                    <th scope="col">Line</th>
                    <th scope="col">Problem</th>
                  </tr>
                </thead>
                <tbody>
                  {result.problems.map((problem) => (
                    <tr key={problem.line}>
                      <td>{problem.line}</td>
                      <td>{problem.message}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </section>
      )}

      <section className="panel">
        <h2>What the file needs</h2>
        <p className="muted">
          The first line names the columns, in any order. Names from the original hackathon dataset work too. A bad row is
          reported by line number and the rest are still saved.
        </p>
        <TableScroll label="Columns">
          <table>
            <thead>
              <tr>
                <th scope="col">Column</th>
                <th scope="col">What it holds</th>
                <th scope="col">Also accepted as</th>
              </tr>
            </thead>
            <tbody>
              {COLUMNS.map((column) => (
                <tr key={column.name}>
                  <th scope="row">
                    <code>{column.name}</code>
                  </th>
                  <td>{column.holds}</td>
                  <td>
                    <code className="muted">{column.also}</code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      </section>
    </div>
  )
}
