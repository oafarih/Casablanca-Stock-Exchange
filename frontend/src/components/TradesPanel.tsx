import { useCallback, useMemo, useState } from 'react'
import { fetchAssetTrades } from '../api.ts'
import { formatCount, formatDate, formatIndex, formatMadDetail } from '../format.ts'
import { stepDay } from '../series.ts'
import { useApi } from '../useApi.ts'

type Props = {
  symbol: string
  tradeDays: string[]
  firstDate: string
  lastDate: string
}

export function TradesPanel({ symbol, tradeDays, firstDate, lastDate }: Props) {
  const [day, setDay] = useState<string | null>(null)
  const load = useCallback((signal: AbortSignal) => fetchAssetTrades(symbol, day, signal), [symbol, day])
  const { data, error } = useApi(load)
  const shown = day ?? data?.date ?? null
  const previous = shown === null ? null : stepDay(tradeDays, shown, -1)
  const next = shown === null ? null : stepDay(tradeDays, shown, 1)
  const total = useMemo(
    () => (data ? data.trades.reduce((sum, trade) => sum + (trade.value ?? 0), 0) : 0),
    [data],
  )

  return (
    <section className="panel chart-card" aria-label="Trades">
      <header className="chart-header">
        <h2 className="chart-title">Trades{shown === null ? '' : ` on ${formatDate(shown)}`}</h2>
        <div className="day-picker">
          <button type="button" className="chip" disabled={previous === null} onClick={() => setDay(previous)}>
            ← Previous
          </button>
          <label className="visually-hidden" htmlFor="trade-day">
            Trading day
          </label>
          <input
            id="trade-day"
            type="date"
            className="date-input"
            min={firstDate}
            max={lastDate}
            value={shown ?? ''}
            onChange={(event) => event.target.value && setDay(event.target.value)}
          />
          <button type="button" className="chip" disabled={next === null} onClick={() => setDay(next)}>
            Next →
          </button>
        </div>
      </header>
      {error ? (
        <p className="muted">Couldn't load trades ({error}).</p>
      ) : data === null ? (
        <p className="muted">Loading trades…</p>
      ) : data.trades.length === 0 ? (
        <p className="muted chart-empty">
          {data.date === null ? 'No trades recorded for this asset.' : 'No trades on this day.'}
        </p>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Market</th>
                <th scope="col">Price (MAD)</th>
                <th scope="col">Quantity</th>
                <th scope="col">Value</th>
                <th scope="col">Contracts</th>
              </tr>
            </thead>
            <tbody>
              {data.trades.map((trade, index) => (
                <tr key={index}>
                  <td>{trade.market ?? ''}</td>
                  <td>{trade.price === null ? '' : formatIndex(trade.price)}</td>
                  <td>{trade.quantity === null ? '' : formatCount(trade.quantity)}</td>
                  <td>{trade.value === null ? '' : formatMadDetail(trade.value)}</td>
                  <td>{trade.contracts === null ? '' : formatCount(trade.contracts)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <th scope="row">Total</th>
                <td />
                <td />
                <td>{formatMadDetail(total)}</td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </section>
  )
}
