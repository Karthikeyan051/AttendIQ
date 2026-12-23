/**
 * Attendance Table page — live-updating sortable attendance records.
 */
import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Search, Download, ArrowUpDown } from 'lucide-react'
import { useStore } from '../store'
import { api } from '../lib/api'

const STATE_LABEL: Record<string, { label: string; color: string }> = {
  confirmed: { label: 'Present',    color: '#22c55e' },
  desk:      { label: 'At Desk',    color: '#06b6d4' },
  uncertain: { label: 'Uncertain',  color: '#f59e0b' },
  unknown:   { label: 'Unknown',    color: '#ef4444' },
  grace:     { label: 'Away',       color: '#a855f7' },
}

function StatusBadge({ state }: { state: string }) {
  const { label, color } = STATE_LABEL[state] ?? { label: state, color: '#374151' }
  return (
    <span
      className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium"
      style={{ backgroundColor: color + '22', color, border: `1px solid ${color}44` }}
    >
      <span className="w-1.5 h-1.5 rounded-full inline-block" style={{ backgroundColor: color }} />
      {label}
    </span>
  )
}

type SortKey = 'person_name' | 'state' | 'recognition_confidence'

export default function AttendancePage() {
  const entities  = useStore((s) => s.entities)
  const [search, setSearch]     = useState('')
  const [sortKey, setSortKey]   = useState<SortKey>('person_name')
  const [sortAsc, setSortAsc]   = useState(true)
  const [stateFilter, setStateFilter] = useState<string>('all')

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setSortAsc(!sortAsc)
    else { setSortKey(key); setSortAsc(true) }
  }

  const filtered = entities
    .filter((e) => {
      const matchSearch = !search || (e.person_name ?? 'Unknown').toLowerCase().includes(search.toLowerCase())
      const matchState  = stateFilter === 'all' || e.state === stateFilter
      return matchSearch && matchState
    })
    .sort((a, b) => {
      let va: string | number = a[sortKey] ?? ''
      let vb: string | number = b[sortKey] ?? ''
      if (typeof va === 'string') va = va.toLowerCase()
      if (typeof vb === 'string') vb = vb.toLowerCase()
      return (va < vb ? -1 : va > vb ? 1 : 0) * (sortAsc ? 1 : -1)
    })

  return (
    <div className="h-full flex flex-col p-4 gap-4 overflow-hidden">
      {/* Controls */}
      <div className="flex items-center gap-3 shrink-0">
        {/* Search */}
        <div className="relative flex-1 max-w-xs">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            placeholder="Search name..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-9 pr-3 py-2 bg-bg-card border border-bg-border rounded-lg text-sm text-white placeholder-slate-500 focus:outline-none focus:border-accent"
          />
        </div>

        {/* State filter */}
        <div className="flex gap-1">
          {['all', 'confirmed', 'desk', 'uncertain', 'grace'].map((s) => (
            <button
              key={s}
              onClick={() => setStateFilter(s)}
              className={`px-2.5 py-1 rounded text-xs font-medium capitalize transition-colors ${
                stateFilter === s
                  ? 'bg-accent text-white'
                  : 'text-slate-500 hover:text-white bg-bg-card border border-bg-border'
              }`}
            >
              {s}
            </button>
          ))}
        </div>

        <div className="flex-1" />

        {/* Export */}
        <a
          href={api.attendance.exportCsv()}
          download
          className="flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium bg-bg-card border border-bg-border text-slate-300 hover:border-state-confirmed hover:text-state-confirmed transition-colors"
        >
          <Download size={12} /> CSV
        </a>
        <a
          href={api.attendance.exportJson()}
          download
          className="flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium bg-bg-card border border-bg-border text-slate-300 hover:border-accent hover:text-accent transition-colors"
        >
          <Download size={12} /> JSON
        </a>
      </div>

      {/* Stats row */}
      <div className="flex gap-4 shrink-0">
        {[
          { label: 'Total in Room', value: entities.length, color: '#06b6d4' },
          { label: 'Confirmed',     value: entities.filter(e => e.is_confirmed).length, color: '#22c55e' },
          { label: 'Unknown',       value: entities.filter(e => e.state === 'unknown').length, color: '#ef4444' },
          { label: 'Away',          value: entities.filter(e => e.state === 'grace').length, color: '#a855f7' },
        ].map(({ label, value, color }) => (
          <div key={label} className="card px-4 py-3 flex items-center gap-3">
            <span className="text-2xl font-bold font-mono" style={{ color }}>{value}</span>
            <span className="text-xs text-slate-400">{label}</span>
          </div>
        ))}
      </div>

      {/* Table */}
      <div className="flex-1 card overflow-hidden flex flex-col">
        {/* Header */}
        <div className="grid grid-cols-5 gap-2 px-4 py-2 border-b border-bg-border text-xs text-slate-500 font-medium uppercase tracking-wider">
          {[
            { key: 'person_name', label: 'Name' },
            { key: 'state', label: 'Status' },
            { key: null, label: 'Seat' },
            { key: 'recognition_confidence', label: 'Confidence' },
            { key: null, label: 'Track ID' },
          ].map(({ key, label }) => (
            <button
              key={label}
              onClick={() => key && toggleSort(key as SortKey)}
              className={`flex items-center gap-1 text-left ${key ? 'hover:text-white' : ''} transition-colors`}
            >
              {label}
              {key && <ArrowUpDown size={10} />}
            </button>
          ))}
        </div>

        {/* Rows */}
        <div className="flex-1 overflow-y-auto">
          <AnimatePresence>
            {filtered.length === 0 ? (
              <div className="flex items-center justify-center h-32 text-slate-600 text-sm">
                No people detected
              </div>
            ) : (
              filtered.map((entity, i) => (
                <motion.div
                  key={entity.track_id}
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0 }}
                  transition={{ delay: i * 0.03 }}
                  className="grid grid-cols-5 gap-2 px-4 py-2.5 border-b border-bg-border/50 hover:bg-bg-hover transition-colors text-sm"
                >
                  <div className="font-medium text-white">
                    {entity.person_name ?? <span className="text-slate-500">Unknown</span>}
                  </div>
                  <div><StatusBadge state={entity.state} /></div>
                  <div className="font-mono text-slate-400">
                    {entity.seat_id ? `Seat ${entity.seat_id}` : '—'}
                  </div>
                  <div className="font-mono">
                    <span style={{ color: entity.color_hex }}>
                      {(entity.recognition_confidence * 100).toFixed(1)}%
                    </span>
                  </div>
                  <div className="font-mono text-slate-500 text-xs">
                    #{entity.track_id}
                  </div>
                </motion.div>
              ))
            )}
          </AnimatePresence>
        </div>
      </div>
    </div>
  )
}

