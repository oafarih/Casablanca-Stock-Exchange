import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router'
import { fetchAssets, fetchConcentration, fetchMarketActivity, fetchMarketDaily, fetchOverview } from '../api.ts'
import type { ConcentrationWeek, MarketActivityDay } from '../api.ts'
import { ChipGroup } from '../components/ChipGroup.tsx'
import { MarketMap } from '../components/MarketMap.tsx'
import { MoversPanel } from '../components/MoversPanel.tsx'
import { StatCard } from '../components/StatCard.tsx'
import { TimeSeriesChart } from '../components/TimeSeriesChart.tsx'
import type { Series } from '../components/TimeSeriesChart.tsx'
import { formatDate, formatIndex, formatMad, formatMadDetail, formatShare } from '../format.ts'
import {
  AVERAGE_WINDOWS,
  RANGES,
  buildSeries,
  rangeStart,
} from '../series.ts'
import type { AverageWindow, RangeKey } from '../series.ts'
import { assetUrl } from '../routes.ts'
import { ACCENT, CONTEXT } from '../theme.ts'
import { useApi } from '../useApi.ts'

const MASI_SERIES: Series[] = [{ key: 'value', name: 'MASI', color: ACCENT, area: true }]

function withAverage(days: AverageWindow): Series[] {
  return [
    { key: 'value', name: 'Daily', color: CONTEXT },
    { key: 'average', name: `${days}-day average`, color: ACCENT },
  ]
}

const TOP_SERIES: Series[] = [{ key: 'value', name: 'Top 5 share', color: ACCENT }]

export function OverviewPage() {
  const overview = useApi(fetchOverview)
  const daily = useApi(fetchMarketDaily)
  const assets = useApi(fetchAssets)
  const activity = useApi(fetchMarketActivity)
  const navigate = useNavigate()
  const [range, setRange] = useState<RangeKey>('1Y')
  const [averageWindow, setAverageWindow] = useState<AverageWindow>(20)

  const charts = useMemo(() => {
    const rows = daily.data ?? []
    if (rows.length === 0) return null
    const start = rangeStart(rows[rows.length - 1].date, range)
    return {
      start,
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
  const latestActivity = activity.data?.at(-1) ?? null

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

      {assets.error ? (
        <p className="muted">Couldn't load the latest session ({assets.error}).</p>
      ) : assets.data === null ? (
        <p className="muted">Loading the latest session…</p>
      ) : (
        <>
          <MoversPanel assets={assets.data} latest={latestActivity} />
          <MarketMap assets={assets.data} onSelect={(symbol) => navigate(assetUrl(symbol))} />
        </>
      )}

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

      <h2 className="section-title">Market activity</h2>
      {activity.error ? (
        <p className="muted">Couldn't load market activity ({activity.error}).</p>
      ) : activity.data === null ? (
        <p className="muted">Loading market activity…</p>
      ) : (
        <ActivityCharts
          rows={activity.data}
          start={charts.start}
          averageWindow={averageWindow}
          averageSeries={averageSeries}
        />
      )}
    </>
  )
}

type ActivityProps = {
  rows: MarketActivityDay[]
  start: string | null
  averageWindow: AverageWindow
  averageSeries: Series[]
}

function ActivityCharts({ rows, start, averageWindow, averageSeries }: ActivityProps) {
  const concentration = useApi(fetchConcentration)
  const charts = useMemo(
    () => ({
      advancing: buildSeries(rows, 'advancing_share', averageWindow, start),
      active: buildSeries(rows, 'active_share', averageWindow, start),
      turnover: buildSeries(rows, 'turnover', averageWindow, start),
    }),
    [rows, start, averageWindow],
  )
  const topShare = useMemo(
    () =>
      buildSeries(
        (concentration.data ?? []).map((row: ConcentrationWeek) => ({ date: row.week, top_share: row.top_share })),
        'top_share',
        null,
        start,
      ),
    [concentration.data, start],
  )

  return (
    <>
      <TimeSeriesChart
        title="Stocks that rose (%)"
        note="Share of the stocks in each bulletin that closed higher than the session before."
        points={charts.advancing}
        series={averageSeries}
        formatValue={formatShare}
        compactAxis={false}
      />
      <TimeSeriesChart
        title="Stocks with over 100K MAD traded (%)"
        note="Share of the stocks in each bulletin whose traded value passed 100,000 MAD."
        points={charts.active}
        series={averageSeries}
        formatValue={formatShare}
        compactAxis={false}
      />
      <TimeSeriesChart
        title="Turnover (% of market cap)"
        note="Total traded value divided by total market capitalization, each session."
        points={charts.turnover}
        series={averageSeries}
        formatValue={formatShare}
        compactAxis={false}
      />
      {concentration.error ? (
        <p className="muted">Couldn't load trading concentration ({concentration.error}).</p>
      ) : concentration.data === null ? (
        <p className="muted">Loading trading concentration…</p>
      ) : (
        <TimeSeriesChart
          title="Traded value in the 5 largest stocks (%)"
          note="Each week, the share of traded value that went to the 5 stocks with the largest market capitalization."
          points={topShare}
          series={TOP_SERIES}
          formatValue={formatShare}
          compactAxis={false}
        />
      )}
    </>
  )
}
