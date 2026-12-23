/**
 * Settings page — runtime configuration sliders and toggles.
 */
import { useState, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Settings, Server, Camera, Eye, Cpu } from 'lucide-react'
import { api } from '../lib/api'
import type { AppSettings } from '../types'

function SliderRow({
  label, value, min, max, step, unit, onChange
}: {
  label: string; value: number; min: number; max: number; step: number; unit: string
  onChange: (v: number) => void
}) {
  return (
    <div className="flex items-center gap-4">
      <div className="w-48 text-sm text-slate-300">{label}</div>
      <input
        type="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        className="flex-1 accent-state-confirmed"
      />
      <div className="w-20 text-right font-mono text-sm text-state-confirmed">
        {value}{unit}
      </div>
    </div>
  )
}

export default function SettingsPage() {
  const qc = useQueryClient()

  const { data } = useQuery({
    queryKey: ['settings'],
    queryFn: () => api.settings.get() as Promise<AppSettings>,
  })

  const [local, setLocal] = useState<AppSettings>({
    overlay_mode: 'brackets',
    app_mode: 'college',
    debug_mode: false,
    similarity_threshold: 0.45,
    grace_period_seconds: 120,
  })

  useEffect(() => {
    if (data) setLocal(data)
  }, [data])

  const { mutate: saveSettings, isPending } = useMutation({
    mutationFn: (s: Partial<AppSettings>) => api.settings.update(s),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['settings'] }),
  })

  const save = (patch: Partial<AppSettings>) => {
    setLocal((prev) => ({ ...prev, ...patch }))
    saveSettings(patch)
  }

  const overlayOptions = ['brackets', 'box', 'silhouette'] as const
  const modeOptions    = ['college', 'office'] as const

  return (
    <div className="h-full p-6 overflow-y-auto space-y-6 max-w-2xl">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Settings size={20} className="text-slate-400" />
        <h1 className="text-lg font-bold text-white">Settings</h1>
        {isPending && <span className="text-xs text-state-uncertain font-mono animate-pulse">saving...</span>}
      </div>

      {/* Overlay */}
      <div className="card p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white mb-2">
          <Eye size={15} className="text-accent" /> Overlay Style
        </div>
        <div className="flex gap-2">
          {overlayOptions.map((o) => (
            <button
              key={o}
              onClick={() => save({ overlay_mode: o })}
              className={`flex-1 py-2 rounded-lg text-sm font-medium capitalize border transition-colors ${
                local.overlay_mode === o
                  ? 'bg-accent border-accent text-white'
                  : 'bg-bg-card border-bg-border text-slate-400 hover:text-white hover:border-slate-500'
              }`}
            >
              {o}
            </button>
          ))}
        </div>
        <p className="text-xs text-slate-500">
          <strong className="text-slate-400">Brackets</strong> — 4 corner L-shapes (recommended) ·
          <strong className="text-slate-400"> Box</strong> — full rectangle ·
          <strong className="text-slate-400"> Silhouette</strong> — coming soon (YOLO-seg)
        </p>
      </div>

      {/* App mode */}
      <div className="card p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white mb-2">
          <Camera size={15} className="text-state-confirmed" /> Environment Mode
        </div>
        <div className="flex gap-2">
          {modeOptions.map((m) => (
            <button
              key={m}
              onClick={() => save({ app_mode: m })}
              className={`flex-1 py-2 rounded-lg text-sm font-medium capitalize border transition-colors ${
                local.app_mode === m
                  ? 'bg-state-confirmed/10 border-state-confirmed text-state-confirmed'
                  : 'bg-bg-card border-bg-border text-slate-400 hover:text-white hover:border-slate-500'
              }`}
            >
              {m}
            </button>
          ))}
        </div>
      </div>

      {/* Recognition thresholds */}
      <div className="card p-5 space-y-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-white mb-2">
          <Cpu size={15} className="text-state-uncertain" /> Recognition Thresholds
        </div>
        <SliderRow
          label="Similarity threshold"
          value={local.similarity_threshold}
          min={0.2} max={0.8} step={0.01} unit=""
          onChange={(v) => save({ similarity_threshold: v })}
        />
        <SliderRow
          label="Away grace period"
          value={local.grace_period_seconds}
          min={10} max={300} step={5} unit="s"
          onChange={(v) => save({ grace_period_seconds: v })}
        />
      </div>

      {/* System status */}
      <div className="card p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-white mb-4">
          <Server size={15} className="text-state-desk" /> System Status
        </div>
        <div className="space-y-2 text-xs font-mono">
          {[
            { label: 'Backend',   value: 'localhost:8000',   ok: true  },
            { label: 'Pipeline',  value: 'RTX 5050 CUDA',    ok: true  },
            { label: 'Models',    value: 'SCRFD + ArcFace',  ok: true  },
            { label: 'Ollama',    value: 'localhost:11434',   ok: true  },
          ].map(({ label, value, ok }) => (
            <div key={label} className="flex items-center justify-between">
              <span className="text-slate-500">{label}</span>
              <span className={ok ? 'text-state-confirmed' : 'text-state-unknown'}>{value}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

