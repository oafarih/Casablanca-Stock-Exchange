import { useCallback, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  cumulativeReturn,
  dailyReturns,
  drawdown,
  mergeSeries,
  ratio,
  rollingSharpe,
  rollingVolatility,
} from '../analytics.ts'
import type { ValueRow } from '../analytics.ts'
import { fetchAsset, fetchAssetDaily, fetchCorrelations, fetchMarketDaily, fetchVolumeProfile } from '../api.ts'
import type { AssetDay, AssetDetail, Correlation, MarketDay } from '../api.ts'
import { ChipGroup } from '../components/ChipGroup.tsx'
import { RankedBarChart } from '../components/RankedBarChart.tsx'
import type { RankedRow } from '../components/RankedBarChart.tsx'
import { StatCard } from '../components/StatCard.tsx'
import { TimeSeriesChart } from '../components/TimeSeriesChart.tsx'
import type { Series } from '../components/TimeSeriesChart.tsx'
import { TradesPanel } from '../components/TradesPanel.tsx'
import { VolumeProfileChart } from '../components/VolumeProfileChart.tsx'
import {
  formatDate,
  formatDecimal,
  formatIndex,
  formatMad,
  formatMadDetail,
  formatPrice,
  formatShare,
  formatSignedPct,
  truncate,
} from '../format.ts'
import { AVERAGE_WINDOWS, RANGES, buildSeries, rangeStart } from '../series.ts'
import type { AverageWindow, RangeKey } from '../series.ts'
import { assetUrl } from '../routes.ts'
import { ACCENT, CONTEXT } from '../theme.ts'
import { useApi } from '../useApi.ts'

const CLOSE_SERIES: Series[] = [{ key: 'value', name: 'Close', color: ACCENT, area: true }]
const NAME_LENGTH = 20

function single(name: string): Series[] {
  return [{ key: 'value', name, color: ACCENT }]
}

function withAverage(window: number): Series[] {
  return [
    { key: 'value', name: 'Daily', color: CONTEXT },
    { key: 'average', name: `${window}-day average`, color: ACCENT },
  ]
}

function formatRatio(value: number): string {
  return formatDecimal(value)
}

function asCloses(rows: readonly MarketDay[]): { date: string; close: number | null }[] {
  return rows.map((row) => ({ date: row.date, close: row.masi }))
}

function correlationRows(rows: readonly Correlation[]): RankedRow[] {
  return rows.map((row) => ({
    key: row.symbol,
    label: `${row.symbol} · ${truncate(row.name, NAME_LENGTH)}`,
    value: row.correlation,
    title: `${row.symbol} · ${row.name}`,
    detail: `over ${row.days} common sessions`,
  }))
}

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

  const market = useApi(fetchMarketDaily)
  const navigate = useNavigate()
  const charts = useMemo(() => {
    const returns = dailyReturns(rows)
    const own = cumulativeReturn(rows, start)
    const firstDay = own[0]?.date ?? start
    const lastDay = own.at(-1)?.date
    const turnover = ratio(rows, (row) => row.traded_value, (row) => row.market_cap)
    return {
      close: buildSeries(rows, 'close', null, start),
      tradedValue: buildSeries(rows, 'traded_value', averageWindow, start),
      relative: mergeSeries({
        asset: own,
        masi:
          market.data === null || lastDay === undefined
            ? []
            : cumulativeReturn(asCloses(market.data), firstDay).filter((row) => row.date <= lastDay),
      }),
      drawdown: buildSeries(drawdown(rows, start), 'value', null, start),
      volatility: buildSeries(rollingVolatility(returns, averageWindow), 'value', null, start),
      sharpe: buildSeries(rollingSharpe(returns, averageWindow), 'value', null, start),
      turnover: buildSeries(turnover, 'value', averageWindow, start),
      weight: buildSeries(
        rows.map((row): ValueRow => ({ date: row.date, value: row.market_weight })),
        'value',
        null,
        start,
      ),
    }
  }, [rows, start, averageWindow, market.data])
  const loadCorrelations = useCallback(
    (signal: AbortSignal) => fetchCorrelations(detail.symbol, start, signal),
    [detail.symbol, start],
  )
  const correlations = useApi(loadCorrelations)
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
          label="Window"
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

      <h2 className="section-title">Returns and risk</h2>
      <TimeSeriesChart
        title="Return since the start of the range (%)"
        note="Change in close from the first session in the range, next to MASI over the same sessions. Closes are adjusted for splits and other share changes."
        points={charts.relative}
        series={[
          { key: 'asset', name: detail.symbol, color: ACCENT },
          { key: 'masi', name: 'MASI', color: CONTEXT },
        ]}
        formatValue={formatSignedPct}
        compactAxis={false}
        baseline={0}
      />
      <TimeSeriesChart
        title="Drawdown (%)"
        note="How far the close is below its highest close so far in the range."
        points={charts.drawdown}
        series={single('Drawdown')}
        formatValue={formatSignedPct}
        compactAxis={false}
        baseline={0}
      />
      <TimeSeriesChart
        title={`${averageWindow}-day volatility (annualized %)`}
        note={`Standard deviation of daily returns over the last ${averageWindow} sessions, scaled to a year of 252 sessions.`}
        points={charts.volatility}
        series={single('Volatility')}
        formatValue={formatShare}
        compactAxis={false}
      />
      <TimeSeriesChart
        title={`${averageWindow}-day Sharpe ratio`}
        note={`Average daily return above a 2.5% yearly risk-free rate, divided by its standard deviation over the last ${averageWindow} sessions, scaled to a year.`}
        points={charts.sharpe}
        series={single('Sharpe ratio')}
        formatValue={formatRatio}
        compactAxis={false}
        baseline={0}
      />

      <h2 className="section-title">Trading</h2>
      <TimeSeriesChart
        title="Traded value (MAD)"
        points={charts.tradedValue}
        series={withAverage(averageWindow)}
        formatValue={formatMadDetail}
        compactAxis
      />
      <TimeSeriesChart
        title="Turnover (% of market cap)"
        note="Traded value divided by market capitalization, each session."
        points={charts.turnover}
        series={withAverage(averageWindow)}
        formatValue={formatShare}
        compactAxis={false}
      />
      <TimeSeriesChart
        title="Share of total market cap (%)"
        note="This stock's market capitalization as a share of the whole market."
        points={charts.weight}
        series={single('Share')}
        formatValue={formatShare}
        compactAxis={false}
      />
      {profile.error ? (
        <p className="muted">Couldn't load traded value by price ({profile.error}).</p>
      ) : profile.data === null ? (
        <p className="muted">Loading traded value by price…</p>
      ) : (
        <VolumeProfileChart bins={profile.data} lastClose={detail.close?.value ?? null} />
      )}

      <h2 className="section-title">Correlation</h2>
      {correlations.error ? (
        <p className="muted">Couldn't load correlations ({correlations.error}).</p>
      ) : correlations.data === null ? (
        <p className="muted">Loading correlations…</p>
      ) : (
        <RankedBarChart
          title="Most and least correlated stocks"
          note="Correlation of daily changes with each other stock over the range, from 1 (move together) to −1 (move opposite). Stocks need at least 20 sessions in common. Click a bar to open the stock."
          rows={correlationRows(correlations.data)}
          formatValue={formatRatio}
          axisSuffix=""
          labelHeader="Stock"
          valueHeader="Correlation"
          emptyText="Not enough sessions in this range to compare with other stocks."
          onSelect={(row) => navigate(assetUrl(row.key))}
        />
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
