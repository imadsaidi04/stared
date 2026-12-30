import { useEffect, useState, type FormEvent } from 'react'
import { AIRPORT_NAMES } from './airports'
import { formatDay } from './plan'

type Trip = { id: string; airport: string; local_date: string; tips: string[] }

const TIP_NAMES: Record<string, string> = {
  'wait-forecast': 'The wait estimate',
  'leave-by': 'The leave-home time',
  precheck: 'The PreCheck tip',
  'best-time': 'The go-earlier tip',
}

function TripForm({ trip, userId, onSaved }: { trip: Trip; userId: string; onSaved: () => void }) {
  const [wait, setWait] = useState('')
  const [helpful, setHelpful] = useState<Record<string, string>>({})
  const [message, setMessage] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setMessage(null)
    const rated = Object.entries(helpful).filter(([, v]) => v !== '').map(([k, v]) => [k, v === 'yes'])
    try {
      const response = await fetch('/api/feedback/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          trip_id: trip.id,
          actual_wait: wait === '' ? null : Number(wait),
          helpful: Object.fromEntries(rated),
        }),
      })
      const data = await response.json().catch(() => null)
      if (!response.ok) {
        throw new Error(data ? Object.values(data).flat().join(' ') : "We couldn't save that. Try again.")
      }
      onSaved()
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "We couldn't save that. Try again.")
      setSaving(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <h3>{AIRPORT_NAMES[trip.airport] ?? trip.airport}, {formatDay(trip.local_date)}</h3>
      <label htmlFor={`wait-${trip.id}`}>Minutes you waited in security</label>
      <input id={`wait-${trip.id}`} type="number" min={0} max={240} value={wait} onChange={(e) => setWait(e.target.value)} />
      {trip.tips.map((tip) => (
        <div className="rate" key={tip}>
          <label htmlFor={`${tip}-${trip.id}`}>{TIP_NAMES[tip] ?? tip}</label>
          <select id={`${tip}-${trip.id}`} value={helpful[tip] ?? ''} onChange={(e) => setHelpful({ ...helpful, [tip]: e.target.value })}>
            <option value="">No answer</option>
            <option value="yes">Helpful</option>
            <option value="no">Not helpful</option>
          </select>
        </div>
      ))}
      <button className="submit" disabled={saving || (wait === '' && !Object.values(helpful).some(Boolean))}>
        {saving ? 'Saving' : 'Send feedback'}
      </button>
      {message && <p role="alert">{message}</p>}
    </form>
  )
}

async function post(url: string, body: unknown) {
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    throw new Error(data ? Object.values(data).flat().join(' ') : "We couldn't save that. Try again.")
  }
  return data
}

/** Report a flight you took, even if you never planned it here. */
function ReportForm({ userId, airports, onSaved }: { userId: string; airports: string[]; onSaved: () => void }) {
  const [airport, setAirport] = useState('')
  const [departure, setDeparture] = useState('')
  const [wait, setWait] = useState('')
  const [precheck, setPrecheck] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setMessage(null)
    if (new Date(departure) >= new Date()) {
      setMessage('Choose a flight that has already departed.')
      return
    }
    setSaving(true)
    try {
      // Planning records what we predict; the report is then compared with it.
      const plan = await post('/api/plan/', { user_id: userId, airport, departure, has_precheck: precheck })
      if (!plan.trip_id) throw new Error("We couldn't save that. Try again.")
      await post('/api/feedback/', { user_id: userId, trip_id: plan.trip_id, actual_wait: Number(wait) })
      setMessage(`Saved. We predicted ${Math.round(plan.forecast.typical_min)} min and you waited ${wait} min.`)
      setWait('')
      setDeparture('')
      onSaved()
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "We couldn't save that. Try again.")
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <h3>Report a past flight</h3>
      <label htmlFor="report-airport">Airport</label>
      <select id="report-airport" value={airport} onChange={(e) => setAirport(e.target.value)} required>
        <option value="">Choose an airport</option>
        {airports.map((code) => (
          <option key={code} value={code}>{AIRPORT_NAMES[code] ? `${AIRPORT_NAMES[code]} (${code})` : code}</option>
        ))}
      </select>
      <label htmlFor="report-departure">Flight departed</label>
      <input id="report-departure" type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} required />
      <label htmlFor="report-wait">Minutes you waited in security</label>
      <input id="report-wait" type="number" min={0} max={240} value={wait} onChange={(e) => setWait(e.target.value)} required />
      <label className="check">
        <input type="checkbox" checked={precheck} onChange={(e) => setPrecheck(e.target.checked)} />
        I used TSA PreCheck
      </label>
      <button className="submit" disabled={saving || !airport}>{saving ? 'Saving' : 'Send report'}</button>
      {message && <p role="status">{message}</p>}
    </form>
  )
}

type Accuracy = {
  overall: {
    reports: number; error_min: number | null; within_planning_pct: number | null; compared: number
    error_without_learning_min: number | null; error_with_learning_min: number | null
  }
  mine: { id: string; airport: string; local_date: string; predicted: number; actual: number }[]
}

function AccuracyPanel({ data }: { data: Accuracy }) {
  const { overall, mine } = data
  return (
    <div>
      <h3>How accurate are we?</h3>
      {overall.reports === 0 ? (
        <p>No reports yet. The first one starts the score.</p>
      ) : (
        <>
          <p>
            Across {overall.reports} {overall.reports === 1 ? 'report' : 'reports'}, our estimate was off by{' '}
            <strong>{overall.error_min} min</strong> on average, and {overall.within_planning_pct}% of waits were within
            the time we planned for.
          </p>
          {overall.compared > 0 && (
            <p className="muted">
              Average miss on {overall.compared} of them: {overall.error_without_learning_min} min without feedback
              learning, {overall.error_with_learning_min} min with it.
            </p>
          )}
          {overall.reports < 30 && <p className="muted">Too few reports to judge accuracy yet.</p>}
        </>
      )}
      {mine.length > 0 && (
        <table>
          <thead><tr><th>Your flight</th><th>Predicted</th><th>Actual</th></tr></thead>
          <tbody>
            {mine.map((row) => (
              <tr key={row.id}>
                <td>{row.airport}, {formatDay(row.local_date)}</td><td>{row.predicted} min</td><td>{row.actual} min</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

/** Optional feedback for flights that have already departed. */
export default function PastTrips({ userId, airports, refreshKey }: { userId: string; airports: string[]; refreshKey: unknown }) {
  const [trips, setTrips] = useState<Trip[]>([])
  const [thanks, setThanks] = useState(false)
  const [accuracy, setAccuracy] = useState<Accuracy | null>(null)
  const [saved, setSaved] = useState(0)

  useEffect(() => {
    fetch(`/api/accuracy/?user_id=${userId}`)
      .then((r) => (r.ok ? r.json() : null))
      .then(setAccuracy)
      .catch(() => setAccuracy(null))
  }, [userId, saved])

  useEffect(() => {
    fetch(`/api/trips/?user_id=${userId}`)
      .then((r) => (r.ok ? r.json() : { trips: [] }))
      .then((d: { trips: Trip[] }) => setTrips(d.trips))
      .catch(() => setTrips([]))
  }, [userId, refreshKey, saved])

  return (
    <section className="band feedback" id="feedback" aria-labelledby="feedback-title">
      <div className="wrap">
        <h2 id="feedback-title">How was your flight day?</h2>
        <p className="muted" role="status">
          {thanks ? 'Thanks. Your report will shape later estimates.' : 'Optional. Answer as much or as little as you like.'}
        </p>
        <div className="trip-grid">
          {trips.map((trip) => (
            <TripForm
              key={trip.id}
              trip={trip}
              userId={userId}
              onSaved={() => {
                setTrips((all) => all.filter((t) => t.id !== trip.id))
                setThanks(true)
                setSaved((n) => n + 1)
              }}
            />
          ))}
          <ReportForm userId={userId} airports={airports} onSaved={() => setSaved((n) => n + 1)} />
          {accuracy && <AccuracyPanel data={accuracy} />}
        </div>
      </div>
    </section>
  )
}
