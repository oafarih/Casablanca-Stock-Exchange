import { useCallback, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router'
import { fetchAsset, fetchAssetDaily, fetchVolumeProfile } from '../api.ts'
import type { AssetDay, AssetDetail } from '../api.ts'
import { ChipGroup } from '../components/ChipGroup.tsx'
import { StatCard } from '../components/StatCard.tsx'
import { TimeSeriesChart } from '../components/TimeSeriesChart.tsx'
import type { Series } from '../components/TimeSeriesChart.tsx'
import { TradesPanel } from '../components/TradesPanel.tsx'
import { VolumeProfileChart } from '../components/VolumeProfileChart.tsx'
import { formatDate, formatIndex, formatMad, formatMadDetail, formatPrice, formatShare } from '../format.ts'
import { AVERAGE_WINDOWS, RANGES, buildSeries, rangeStart } from '../series.ts'
import type { AverageWindow, RangeKey } from '../series.ts'
import { ACCENT, CONTEXT } from '../theme.ts'
import { useApi } from '../useApi.ts'

const CLOSE_SERIES: Series[] = [{ key: 'value', name: 'Close', color: ACCENT, area: true }]

export function AssetDetailPage() {
  const { symbol = '' } = useParams()
  return <AssetLoader key={symbol} symbol={symbol} />
}

function AssetLoader({ symbol }: { symbol: string }) {
  const loadDetail = useCallback((signal: AbortSignal) => fetchAsset(symbol, signal), [symbol])
  const loadDaily = useCallback((signal: AbortSignal) => fetchAssetDaily(symbol, signal), [symbol])
  const detail = useApi(loadDetail)
  const daily = useApi(loadDaily)

  if (detail.status === 404) {
    return (
      <div className="status">
        <p>No asset with the symbol “{symbol}”.</p>
        <Link to="/assets" className="back-link">
          ← All assets
        </Link>
      </div>
    )
  }
  const error = detail.error ?? daily.error
  if (error) {
    return <p className="status">Couldn't load {symbol} ({error}). Is the API running?</p>
  }
  if (detail.data === null || daily.data === null) {
    return <p className="status">Loading {symbol}…</p>
  }
  return <AssetView detail={detail.data} rows={daily.data} />
}

function AssetView({ detail, rows }: { detail: AssetDetail; rows: AssetDay[] }) {
  const [range, setRange] = useState<RangeKey>('1Y')
  const [averageWindow, setAverageWindow] = useState<AverageWindow>(20)
  const start = rangeStart(detail.date, range)

  const charts = useMemo(
    () => ({
      close: buildSeries(rows, 'close', null, start),
      tradedValue: buildSeries(rows, 'traded_value', averageWindow, start),
    }),
    [rows, start, averageWindow],
  )
  const tradeDays = useMemo(
    () => rows.filter((row) => (row.traded_value ?? 0) > 0).map((row) => row.date),
    [rows],
  )
  const loadProfile = useCallback(
    (signal: AbortSignal) => fetchVolumeProfile(detail.symbol, start, signal),
    [detail.symbol, start],
  )
  const profile = useApi(loadProfile)

  const facts = [
    detail.sector,
    `Data from ${formatDate(detail.first_date)}`,
    detail.market_weight === null ? null : `${formatShare(detail.market_weight)} of market cap`,
  ].filter((fact): fact is string => fact !== null)

  return (
    <>
      <Link to="/assets" className="back-link">
        ← All assets
      </Link>
      <div className="page-heading">
        <h1>
          {detail.name} <span className="symbol-badge">{detail.symbol}</span>
        </h1>
        <p className="muted">{facts.join(' · ')}</p>
        <p className="muted">
          {detail.listed
            ? `Latest bulletin: ${formatDate(detail.date)}`
            : `Not in the latest bulletin. Last seen ${formatDate(detail.date)}.`}
        </p>
      </div>

      <div className="stat-grid">
        <StatCard label="Close" change={detail.close} formatValue={formatPrice} />
        <StatCard label="Market capitalization" change={detail.market_cap} formatValue={formatMad} />
        <StatCard label="Traded value" change={detail.traded_value} formatValue={formatMad} />
      </div>

      <div className="filter-row">
        <ChipGroup label="Range" options={RANGES} value={range} onChange={setRange} />
        <ChipGroup
          label="Moving average"
          options={AVERAGE_WINDOWS}
          value={averageWindow}
          onChange={setAverageWindow}
          formatOption={(days) => `${days}D`}
        />
      </div>

      <TimeSeriesChart
        title="Close price (MAD)"
        points={charts.close}
        series={CLOSE_SERIES}
        formatValue={formatIndex}
        compactAxis={false}
      />
      <TimeSeriesChart
        title="Traded value (MAD)"
        points={charts.tradedValue}
        series={[
          { key: 'value', name: 'Daily', color: CONTEXT },
          { key: 'average', name: `${averageWindow}-day average`, color: ACCENT },
        ]}
        formatValue={formatMadDetail}
        compactAxis
      />
      {profile.error ? (
        <p className="muted">Couldn't load traded value by price ({profile.error}).</p>
      ) : profile.data === null ? (
        <p className="muted">Loading traded value by price…</p>
      ) : (
        <VolumeProfileChart bins={profile.data} lastClose={detail.close?.value ?? null} />
      )}

      <TradesPanel
        symbol={detail.symbol}
        tradeDays={tradeDays}
        firstDate={detail.first_date}
        lastDate={detail.date}
      />
    </>
  )
}
