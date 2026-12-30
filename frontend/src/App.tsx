import { useEffect, useRef, useState, type FormEvent } from 'react'
import { AIRPORT_NAMES } from './airports'
import PastTrips from './PastTrips'
import type { Plan } from './plan'
import Results from './Results'
import Scene from './Scene'

// API calls are relative: Vite forwards /api to Django (see vite.config.ts).

const OPTIONS = [
  { key: 'has_precheck', label: 'I have TSA PreCheck' },
  { key: 'checked_bag', label: "I'm checking a bag" },
  { key: 'international', label: 'International flight' },
  { key: 'flexible_time', label: 'I can go earlier' },
] as const

type OptionKey = (typeof OPTIONS)[number]['key']

function tomorrowMorning() {
  const d = new Date()
  d.setDate(d.getDate() + 1)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T09:00`
}

/** Anonymous id so your trips and feedback stay yours on this browser. */
function loadUserId() {
  let id = localStorage.getItem('userId')
  if (!id) {
    id = crypto.randomUUID()
    localStorage.setItem('userId', id)
  }
  return id
}

export default function App() {
  const [userId] = useState(loadUserId)
  const [airports, setAirports] = useState<string[]>([])
  const [airport, setAirport] = useState('')
  const [departure, setDeparture] = useState(tomorrowMorning)
  const [drive, setDrive] = useState('45')
  const [options, setOptions] = useState<Record<OptionKey, boolean>>({
    has_precheck: false, checked_bag: false, international: false, flexible_time: false,
  })
  const [plan, setPlan] = useState<Plan | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const results = useRef<HTMLDivElement>(null)

  useEffect(() => {
    fetch('/api/airports/')
      .then((r) => {
        if (!r.ok) throw new Error()
        return r.json()
      })
      .then((d: { airports: string[] }) => {
        setAirports(d.airports)
        setAirport(d.airports.includes('JFK') ? 'JFK' : (d.airports[0] ?? ''))
      })
      .catch(() => setError("We couldn't load the airport list. Check that the server is running, then refresh."))
  }, [])

  useEffect(() => {
    if (!plan) return
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    results.current?.scrollIntoView({ behavior: still ? 'auto' : 'smooth' })
    results.current?.focus({ preventScroll: true })
  }, [plan])

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setLoading(true)
    try {
      const response = await fetch('/api/plan/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ airport, departure, drive_minutes: Number(drive), user_id: userId, ...options }),
      })
      const data = await response.json().catch(() => null)
      if (!response.ok || !data) {
        throw new Error(data ? Object.values(data).flat().join(' ') : "We couldn't reach the server. Try again.")
      }
      setPlan(data as Plan)
    } catch (err) {
      setPlan(null)
      setError(err instanceof Error ? err.message : 'Something went wrong. Try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <div className="hero">
        <Scene />
        <header className="wrap">
          <a className="brand" href="/"><img src="/favicon.svg" alt="" width="32" height="32" />Airport security helper</a>
          <nav><a href="#feedback">Give feedback</a><a href="#how">How it works</a></nav>
        </header>
        <main className="wrap hero-grid">
          <div className="intro">
            <h1>Know when to leave for the airport</h1>
            <p>Get the expected security wait and a leave-by time for your flight, at 30 US airports.</p>
          </div>
          <form onSubmit={submit}>
            <label htmlFor="airport">Departing from</label>
            <select id="airport" value={airport} onChange={(e) => setAirport(e.target.value)} required>
              {airports.length === 0 && <option value="">Loading airports</option>}
              {airports.map((code) => (
                <option key={code} value={code}>{AIRPORT_NAMES[code] ? `${AIRPORT_NAMES[code]} (${code})` : code}</option>
              ))}
            </select>
            <div className="pair">
              <div>
                <label htmlFor="departure">Flight departs</label>
                <input id="departure" type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} required />
              </div>
              <div>
                <label htmlFor="drive">Travel to airport (min)</label>
                <input id="drive" type="number" min={0} max={300} value={drive} onChange={(e) => setDrive(e.target.value)} required />
              </div>
            </div>
            <fieldset>
              <legend>Your trip</legend>
              {OPTIONS.map(({ key, label }) => (
                <label key={key} className="check">
                  <input type="checkbox" checked={options[key]} onChange={(e) => setOptions({ ...options, [key]: e.target.checked })} />
                  {label}
                </label>
              ))}
            </fieldset>
            <button className="submit" disabled={loading || !airport}>{loading ? 'Planning your trip' : 'Plan my trip'}</button>
            {error && <p role="alert">{error}</p>}
          </form>
        </main>
      </div>

      <div ref={results} tabIndex={-1} className="results">{plan && <Results plan={plan} />}</div>

      <PastTrips userId={userId} airports={airports} refreshKey={plan} />

      <section className="band how" id="how">
        <div className="wrap">
          <h2>How it works</h2>
          <div className="how-grid">
            <div>
              <h3>Based on posted waits</h3>
              <p>A neural network estimates waits from what airports posted from April to December 2026. Posted waits are the airport's own estimates, so your line may differ.</p>
            </div>
            <div>
              <h3>Matched to your time</h3>
              <p>We predict for your airport, weekday and hour, about two hours before you depart. Waits are averaged across terminals.</p>
            </div>
            <div>
              <h3>Counted back from departure</h3>
              <p>We aim to have you through security 55 minutes before departure and allow 20 minutes from the curb to the line. Checked bags add an earlier cutoff: 60 minutes, or 90 for international.</p>
            </div>
          </div>
          <p className="note">After your flight you can report your real wait. It is optional, stored under a random id rather than your name, and used to adjust later estimates.</p>
        </div>
      </section>
      <footer className="band">
        <div className="wrap">
          <p>Not affiliated with the TSA or any airport. Always check your airline's cutoff times.</p>
          <p>Wait data: <a href="https://huggingface.co/datasets/digitalhen/us-airport-wait-times">US Airport Security &amp; Immigration Wait Times</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>, averaged by hour.</p>
        </div>
      </footer>
    </>
  )
}
