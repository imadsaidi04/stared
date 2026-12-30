export type HourlyWait = { local_hour: number; typical: number; planning: number; bad_day: number }

export type Plan = {
  airport: string
  departure_local: string
  queue: 'standard' | 'precheck'
  security_hour: number
  serving: string
  learning: { reports: number; adjust_min: number; buffer_min: number }
  data_through: string
  forecast: { typical_min: number; planning_min: number; bad_day_min: number }
  leave_by: { leave_home_by: string; arrive_airport_by: string; security_start: string }
  recommendations: { id: string; score: number; text: string }[]
  hourly: HourlyWait[]
  assumptions: Record<string, number>
}

export function formatHour(hour: number) {
  return `${hour % 12 || 12} ${hour < 12 ? 'AM' : 'PM'}`
}

/**
 * Reads the clock time straight from the ISO text. Going through Date would
 * convert the airport's local time to the browser's time zone.
 */
export function formatClock(iso: string) {
  const hour = Number(iso.slice(11, 13))
  return `${hour % 12 || 12}:${iso.slice(14, 16)} ${hour < 12 ? 'AM' : 'PM'}`
}

export function formatDay(iso: string) {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
}
