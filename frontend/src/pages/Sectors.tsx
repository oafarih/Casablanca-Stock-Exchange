import { useCallback, useState } from 'react'
import type { ReactNode } from 'react'
import { fetchSectorReturns, fetchSectorShares } from '../api.ts'
import type { SectorGrid, SectorPeriod, SectorShareMeasure, SectorWeighting } from '../api.ts'
import { ChipGroup } from '../components/ChipGroup.tsx'
import { Heatmap } from '../components/Heatmap.tsx'
import type { ColorScale } from '../components/Heatmap.tsx'
import { divergingColor, sequentialColor } from '../colors.ts'
import { formatShare, formatSignedPct } from '../format.ts'
import {
  PERIOD_OPTIONS,
  SESSION_OPTIONS,
  WEIGHTING_OPTIONS,
  divergingLimit,
  sequentialMax,
} from '../sectors.ts'
import type { PeriodOption, SessionCount, WeightingOption } from '../sectors.ts'
import { DIVERGING, SEQUENTIAL_BLUE, SEQUENTIAL_ORANGE } from '../theme.ts'
import { useApi } from '../useApi.ts'

const PERIODS: Record<PeriodOption, { key: SectorPeriod; label: string }> = {
  '1D': { key: '1d', label: 'change from the previous session' },
  '5D': { key: '5d', label: 'change over the last 5 sessions' },
  MTD: { key: 'mtd', label: 'change since the last close of the previous month' },
  YTD: { key: 'ytd', label: 'change since the last close of the previous year' },
}
const WEIGHTINGS: Record<WeightingOption, { key: SectorWeighting; label: string }> = {
  Equal: { key: 'equal', label: 'the average of its stocks' },
  'Market cap': { key: 'market_cap', label: 'its stocks weighted by market capitalization' },
}
const SCALE_STEPS = 5

function sequentialScale(ramp: readonly [string, string], max: number): ColorScale {
  return {
    colors: Array.from({ length: SCALE_STEPS }, (_, index) => sequentialColor(ramp, index, SCALE_STEPS - 1)),
    low: '0%',
    high: `${max}%`,
  }
}

export function SectorsPage() {
  const [sessions, setSessions] = useState<SessionCount>(30)
  return (
    <>
      <div className="page-heading">
        <h1>Sectors</h1>
        <p className="muted">How market capitalization, trading and returns are spread across sectors, session by session</p>
      </div>
      <div className="filter-row">
        <ChipGroup label="Sessions" options={SESSION_OPTIONS} value={sessions} onChange={setSessions} />
      </div>
      <ShareHeatmap
        measure="market-cap"
        sessions={sessions}
        ramp={SEQUENTIAL_BLUE}
        title="Share of market capitalization (%)"
        note="Each sector's market capitalization as a share of all stocks with a sector. Rows are sorted by the latest market capitalization."
      />
      <ShareHeatmap
        measure="traded-value"
        sessions={sessions}
        ramp={SEQUENTIAL_ORANGE}
        title="Share of traded value (%)"
        note="Each sector's traded value as a share of the session's total, to see where trading moves from one session to the next."
      />
      <ReturnsHeatmap sessions={sessions} />
    </>
  )
}

type ShareProps = {
  measure: SectorShareMeasure
  sessions: SessionCount
  ramp: readonly [string, string]
  title: string
  note: string
}

function ShareHeatmap({ measure, sessions, ramp, title, note }: ShareProps) {
  const load = useCallback((signal: AbortSignal) => fetchSectorShares(measure, sessions, signal), [measure, sessions])
  const grid = useApi(load)
  return (
    <GridState title={title} grid={grid.data} error={grid.error}>
      {(data) => {
        const max = sequentialMax(data)
        return (
          <Heatmap
            title={title}
            note={note}
            grid={data}
            colorFor={(value) => sequentialColor(ramp, value, max)}
            formatValue={formatShare}
            scale={sequentialScale(ramp, max)}
          />
        )
      }}
    </GridState>
  )
}

function ReturnsHeatmap({ sessions }: { sessions: SessionCount }) {
  const [period, setPeriod] = useState<PeriodOption>('1D')
  const [weighting, setWeighting] = useState<WeightingOption>('Equal')
  const load = useCallback(
    (signal: AbortSignal) => fetchSectorReturns(sessions, PERIODS[period].key, WEIGHTINGS[weighting].key, signal),
    [sessions, period, weighting],
  )
  const grid = useApi(load)
  const title = 'Sector returns (%)'
  const controls = (
    <div className="filter-row">
      <ChipGroup label="Return" options={PERIOD_OPTIONS} value={period} onChange={setPeriod} />
      <ChipGroup label="Weighting" options={WEIGHTING_OPTIONS} value={weighting} onChange={setWeighting} />
    </div>
  )
  return (
    <GridState title={title} grid={grid.data} error={grid.error}>
      {(data) => {
        const limit = divergingLimit(data)
        return (
          <Heatmap
            title={title}
            note={`Each cell is a sector's ${PERIODS[period].label}, as ${WEIGHTINGS[weighting].label}. Gray is no change; values past ±${limit}% take the end colors.`}
            grid={data}
            colorFor={(value) => divergingColor(value, limit)}
            formatValue={formatSignedPct}
            scale={{
              colors: [DIVERGING.negative, DIVERGING.middle, DIVERGING.positive],
              low: `−${limit}%`,
              high: `+${limit}%`,
            }}
            controls={controls}
          />
        )
      }}
    </GridState>
  )
}

type GridStateProps = {
  title: string
  grid: SectorGrid | null
  error: string | null
  children: (grid: SectorGrid) => ReactNode
}

function GridState({ title, grid, error, children }: GridStateProps) {
  if (error) {
    return (
      <section className="panel" aria-label={title}>
        <p className="muted">
          Couldn't load {title.toLowerCase()} ({error}).
        </p>
      </section>
    )
  }
  if (grid === null) {
    return (
      <section className="panel" aria-label={title}>
        <p className="muted">Loading {title.toLowerCase()}…</p>
      </section>
    )
  }
  return <>{children(grid)}</>
}
