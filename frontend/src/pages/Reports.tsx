/**
 * Reports page — attendance analytics with Recharts.
 */
import { useQuery } from '@tanstack/react-query'
import {
  BarChart, Bar, LineChart, Line, XAxis, YAxis,
  CartesianGrid, Tooltip, ResponsiveContainer
} from 'recharts'
import { Download, BarChart3 } from 'lucide-react'
import { api } from '../lib/api'

// Custom tooltip
const CustomTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null
  return (
    <div className="glass rounded-lg px-3 py-2 text-xs">
      <div className="text-slate-300 mb-1">{label}</div>
      {payload.map((p: any) => (
        <div key={p.name} style={{ color: p.color }}>
          {p.name}: <span className="font-mono font-bold">{p.value}</span>
        </div>
      ))}
    </div>
  )
}

export default function ReportsPage() {
  const { data: historyData } = useQuery({
    queryKey: ['session-history'],
    queryFn: () => api.session.history() as Promise<{ sessions: any[] }>,
    refetchInterval: 30_000,
  })

  const sessions = historyData?.sessions ?? []

  // Build chart data from sessions (handles attendee logs and aggregated sessions)
  const chartData = (() => {
    if (!sessions.length) {
      return [{ date: new Date().toISOString().slice(0, 10), present: 1, avgMin: 15 }]
    }

    const isAttendeeList = sessions.some((s: any) => s.person_name && (s.present_minutes !== undefined || s.first_seen))

    if (isAttendeeList) {
      const byDate: Record<string, { present: number; totalMin: number }> = {}
      for (const s of sessions) {
        const d = (s.first_seen || s.last_seen || '').slice(0, 10) || new Date().toISOString().slice(0, 10)
        if (!byDate[d]) byDate[d] = { present: 0, totalMin: 0 }
        byDate[d].present += 1
        byDate[d].totalMin += Number(s.present_minutes || 0)
      }
      return Object.entries(byDate).map(([date, val]) => ({
        date,
        present: val.present,
        avgMin: val.present > 0 ? Math.round(val.totalMin / val.present) : 0,
      }))
    }

    return sessions.slice(-14).map((s: any, i: number) => {
      const date = (s.started_at ?? s.last_updated ?? '').slice(0, 10) || `Session ${i + 1}`
      const persons = Array.isArray(s.sessions)
        ? s.sessions
        : Object.values(s.persons ?? {})
      const present = persons.length
      const avgMin = persons.length > 0
        ? Math.round(
            persons.reduce(
              (acc: number, p: any) =>
                acc + (p.present_minutes ?? (p.active_duration_seconds ? p.active_duration_seconds / 60 : 0)),
              0
            ) / persons.length
          )
        : 0
      return { date, present, avgMin }
    })
  })()

  const today = new Date().toISOString().slice(0, 10)

  return (
    <div className="h-full p-6 overflow-y-auto space-y-6">
      {/* Header */}
      <div className="flex items-center gap-3">
        <BarChart3 size={20} className="text-accent" />
        <h1 className="text-lg font-bold text-white">Attendance Reports</h1>
        <div className="flex-1" />
        <a
          href={api.attendance.exportCsv(today)}
          download
          className="flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium bg-bg-card border border-bg-border text-slate-300 hover:border-state-confirmed hover:text-state-confirmed transition-colors"
        >
          <Download size={12} /> Export Today CSV
        </a>
      </div>

      {/* Charts grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">

        {/* Attendance trend */}
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-white mb-4">Headcount Trend (Last 14 sessions)</h2>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#2a2d35" />
              <XAxis dataKey="date" tick={{ fill: '#6b7280', fontSize: 10 }} />
              <YAxis tick={{ fill: '#6b7280', fontSize: 10 }} />
              <Tooltip content={<CustomTooltip />} />
              <Line
                type="monotone" dataKey="present"
                stroke="#22c55e" strokeWidth={2}
                dot={{ fill: '#22c55e', r: 3 }}
                name="Present"
              />
            </LineChart>
          </ResponsiveContainer>
        </div>

        {/* Avg duration */}
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-white mb-4">Avg Duration per Session (minutes)</h2>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#2a2d35" />
              <XAxis dataKey="date" tick={{ fill: '#6b7280', fontSize: 10 }} />
              <YAxis tick={{ fill: '#6b7280', fontSize: 10 }} />
              <Tooltip content={<CustomTooltip />} />
              <Bar dataKey="avgMin" fill="#06b6d4" radius={[4, 4, 0, 0]} name="Avg (min)" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Session history table */}
      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-bg-border">
          <h2 className="text-sm font-semibold text-white">Session History</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-xs text-slate-500 uppercase tracking-wider border-b border-bg-border">
                <th className="px-5 py-2 text-left">Date</th>
                <th className="px-5 py-2 text-left">Start</th>
                <th className="px-5 py-2 text-left">End</th>
                <th className="px-5 py-2 text-left">Attendees</th>
                <th className="px-5 py-2 text-left">Export</th>
              </tr>
            </thead>
            <tbody>
              {sessions.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-5 py-6 text-center text-slate-600">
                    No sessions recorded yet
                  </td>
                </tr>
              ) : sessions.map((s: any, i: number) => {
                const isAttendee = Boolean(s.person_name)
                const date = (s.first_seen || s.started_at || s.last_seen || '').slice(0, 10)
                const start = (s.first_seen || s.started_at || '').slice(11, 16)
                const end   = (s.last_seen  || s.ended_at   || '').slice(11, 16)
                const duration = s.present_minutes !== undefined ? `${s.present_minutes}m` : '—'
                const label = isAttendee
                  ? `${s.person_name} (${s.status || 'PRESENT'})`
                  : `${Object.keys(s.persons ?? {}).length} people`

                return (
                  <tr key={i} className="border-b border-bg-border/50 hover:bg-bg-hover transition-colors">
                    <td className="px-5 py-2.5 font-mono text-slate-300">{date || '—'}</td>
                    <td className="px-5 py-2.5 font-mono text-slate-400">{start || '—'}</td>
                    <td className="px-5 py-2.5 font-mono text-slate-400">{end   || '—'}</td>
                    <td className="px-5 py-2.5">
                      <span className="font-bold text-state-confirmed font-mono">{label}</span>
                      {isAttendee && <span className="text-slate-500 ml-2 text-xs">({duration})</span>}
                    </td>
                    <td className="px-5 py-2.5">
                      <a
                        href={api.attendance.exportCsv(date)}
                        download
                        className="text-xs text-accent hover:text-white transition-colors"
                      >
                        CSV ↓
                      </a>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

