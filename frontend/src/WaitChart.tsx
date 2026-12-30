import { useState } from 'react'
import { formatHour, type HourlyWait } from './plan'

/** Typical wait per hour as bars; a tick above each bar marks a bad day. */
export default function WaitChart({ hourly, selected }: { hourly: HourlyWait[]; selected: number }) {
  const [active, setActive] = useState<number | null>(null)
  const from = Math.min(4, selected)
  const to = Math.max(22, selected)
  const rows = hourly.filter((row) => row.local_hour >= from && row.local_hour <= to)
  const peak = Math.max(...rows.map((row) => row.bad_day), 1)
  const step = [2, 5, 10, 20, 50].find((s) => peak / s <= 5) ?? 100
  const max = Math.ceil(peak / step) * step
  const ticks = Array.from({ length: max / step + 1 }, (_, i) => i * step)
  const shown = rows.find((row) => row.local_hour === (active ?? selected)) ?? rows[0]

  return (
    <figure className="chart">
      <p className="readout" aria-live="polite">
        <strong>{formatHour(shown.local_hour)}</strong> Typical {Math.round(shown.typical)} min, bad day{' '}
        {Math.round(shown.bad_day)} min
      </p>
      <div className="plot" onMouseLeave={() => setActive(null)}>
        {ticks.map((tick) => (
          <span className="grid" key={tick} style={{ bottom: `${(tick / max) * 100}%` }}>{tick}</span>
        ))}
        <div className="bars">
          {rows.map((row) => (
            <button
              type="button"
              key={row.local_hour}
              className={row.local_hour === selected ? 'bar chosen' : 'bar'}
              aria-label={`${formatHour(row.local_hour)}: typical ${Math.round(row.typical)} minutes, bad day ${Math.round(row.bad_day)} minutes`}
              onMouseEnter={() => setActive(row.local_hour)}
              onFocus={() => setActive(row.local_hour)}
              onBlur={() => setActive(null)}
            >
              <i className="fill" style={{ height: `${(row.typical / max) * 100}%` }} />
              <i className="tick" style={{ bottom: `${(row.bad_day / max) * 100}%` }} />
            </button>
          ))}
        </div>
      </div>
      <div className="hours" aria-hidden="true">
        {rows.map((row, i) => <span key={row.local_hour}>{i % 3 === 0 ? formatHour(row.local_hour) : ''}</span>)}
      </div>
      <figcaption>
        <span><i className="key" />Typical</span>
        <span><i className="key chosen" />Your time</span>
        <span><i className="key line" />Bad day</span>
      </figcaption>
      <details>
        <summary>View as a table</summary>
        <table>
          <thead><tr><th>Hour</th><th>Typical (min)</th><th>Bad day (min)</th></tr></thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.local_hour}>
                <td>{formatHour(row.local_hour)}</td><td>{Math.round(row.typical)}</td><td>{Math.round(row.bad_day)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  )
}
