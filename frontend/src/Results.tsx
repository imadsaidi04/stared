import { AIRPORT_NAMES } from './airports'
import { formatClock, formatDay, type Plan } from './plan'
import WaitChart from './WaitChart'

const TITLES: Record<string, string> = {
  'wait-forecast': 'Expect a line',
  'leave-by': 'Leave on time',
  precheck: 'Use TSA PreCheck',
  'best-time': 'Go a little earlier',
}

export default function Results({ plan }: { plan: Plan }) {
  const leave = plan.leave_by
  const lane = plan.queue === 'precheck' ? 'PreCheck' : 'Standard'
  const steps = [
    { label: 'Leave home', at: leave.leave_home_by },
    { label: 'Arrive at the airport', at: leave.arrive_airport_by },
    { label: 'Join the security line by', at: leave.security_start },
    { label: 'Departure', at: plan.departure_local },
  ]
  return (
    <>
      <section className="band answer" aria-labelledby="answer-title">
        <div className="wrap answer-grid">
          <div>
            <p>{AIRPORT_NAMES[plan.airport] ?? plan.airport} ({plan.airport}), {formatDay(plan.departure_local)}</p>
            <h2 id="answer-title">Leave home by {formatClock(leave.leave_home_by)}</h2>
            {(Math.abs(plan.learning.adjust_min) >= 1 || plan.learning.buffer_min !== 0) && (
              <p>Adjusted using traveler feedback.</p>
            )}
          </div>
          <dl>
            <div><dt>Typical wait</dt><dd>{Math.round(plan.forecast.typical_min)} <small>min</small></dd></div>
            <div><dt>On a bad day</dt><dd>{Math.round(plan.forecast.bad_day_min)} <small>min</small></dd></div>
          </dl>
          <ol className="steps">
            {steps.map((step) => (
              <li key={step.label}>
                <strong>{formatClock(step.at)}</strong>
                <span>{step.label}</span>
                {step.at.slice(0, 10) !== plan.departure_local.slice(0, 10) && <span>{formatDay(step.at)}</span>}
              </li>
            ))}
          </ol>
        </div>
      </section>
      <section className="band">
        <div className="wrap detail-grid">
          <div>
            <h2>Security wait by hour</h2>
            <p className="muted">{lane} lanes, in minutes, averaged across terminals</p>
            <WaitChart hourly={plan.hourly} selected={plan.security_hour} />
          </div>
          <div>
            <h2>What matters most for this trip</h2>
            <ol className="recs">
              {plan.recommendations.map((rec) => (
                <li key={rec.id}><h3>{TITLES[rec.id] ?? 'Tip'}</h3><p>{rec.text}</p></li>
              ))}
            </ol>
          </div>
        </div>
      </section>
    </>
  )
}
