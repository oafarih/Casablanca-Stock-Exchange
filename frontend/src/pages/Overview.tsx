import { useMemo, useState } from 'react'
import { fetchMarketDaily, fetchOverview } from '../api.ts'
import { ChipGroup } from '../components/ChipGroup.tsx'
import { StatCard } from '../components/StatCard.tsx'
import { TimeSeriesChart } from '../components/TimeSeriesChart.tsx'
import type { Series } from '../components/TimeSeriesChart.tsx'
import { formatDate, formatIndex, formatMad, formatMadDetail } from '../format.ts'
import {
  AVERAGE_WINDOWS,
  RANGES,
  buildSeries,
  rangeStart,
} from '../series.ts'
import type { AverageWindow, RangeKey } from '../series.ts'
import { ACCENT, CONTEXT } from '../theme.ts'
import { useApi } from '../useApi.ts'

const MASI_SERIES: Series[] = [{ key: 'value', name: 'MASI', color: ACCENT, area: true }]

function withAverage(days: AverageWindow): Series[] {
  return [
    { key: 'value', name: 'Daily', color: CONTEXT },
    { key: 'average', name: `${days}-day average`, color: ACCENT },
  ]
}

export function OverviewPage() {
  const overview = useApi(fetchOverview)
  const daily = useApi(fetchMarketDaily)
  const [range, setRange] = useState<RangeKey>('1Y')
  const [averageWindow, setAverageWindow] = useState<AverageWindow>(20)

  const charts = useMemo(() => {
    const rows = daily.data ?? []
    if (rows.length === 0) return null
    const start = rangeStart(rows[rows.length - 1].date, range)
    return {
      masi: buildSeries(rows, 'masi', null, start),
      marketCap: buildSeries(rows, 'market_cap', averageWindow, start),
      volume: buildSeries(rows, 'volume', averageWindow, start),
    }
  }, [daily.data, range, averageWindow])

  const error = overview.error ?? daily.error
  if (error) {
    return <p className="status">Couldn't load market data ({error}). Is the API running?</p>
  }
  if (overview.data === null || charts === null) {
    return <p className="status">Loading market data…</p>
  }

  const averageSeries = withAverage(averageWindow)

  return (
    <>
      <div className="page-heading">
        <h1>Market overview</h1>
        <p className="muted">Latest bulletin: {formatDate(overview.data.date)}</p>
      </div>

      <div className="stat-grid">
        <StatCard label="MASI" change={overview.data.masi} formatValue={formatIndex} />
        <StatCard label="Market capitalization" change={overview.data.market_cap} formatValue={formatMad} />
        <StatCard label="Daily volume" change={overview.data.volume} formatValue={formatMad} />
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
        title="MASI"
        points={charts.masi}
        series={MASI_SERIES}
        formatValue={formatIndex}
        compactAxis={false}
      />
      <TimeSeriesChart
        title="Market capitalization (MAD)"
        points={charts.marketCap}
        series={averageSeries}
        formatValue={formatMadDetail}
        compactAxis
      />
      <TimeSeriesChart
        title="Daily volume (MAD)"
        points={charts.volume}
        series={averageSeries}
        formatValue={formatMadDetail}
        compactAxis
      />
    </>
  )
}
