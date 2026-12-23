/**
 * Camera Switcher Dropdown & Modal
 * Supports switching between Windows Video Devices (Camera 0 Laptop, Camera 1 Phone Link)
 * and Wi-Fi Phone Streams (IP Webcam / RTSP / DroidCam).
 */
import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Camera,
  Smartphone,
  Wifi,
  Check,
  ChevronDown,
  Loader2,
  AlertCircle,
  X,
} from 'lucide-react'
import { api } from '../lib/api'

interface CameraDevice {
  id: number
  name: string
  is_active: boolean
}

export default function CameraSwitcher() {
  const qc = useQueryClient()
  const [isOpen, setIsOpen] = useState(false)
  const [showStreamModal, setShowStreamModal] = useState(false)
  const [streamUrl, setStreamUrl] = useState('')
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const { data, isLoading } = useQuery({
    queryKey: ['cameras'],
    queryFn: () => api.cameras.list() as Promise<{
      cameras: CameraDevice[]
      current: { type: string; device_id: number; stream_url: string }
    }>,
    staleTime: 60_000,
  })

  const switchMutation = useMutation({
    mutationFn: (payload: { source_type?: string; device_id?: number; stream_url?: string }) =>
      api.cameras.switch(payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['cameras'] })
      setIsOpen(false)
      setShowStreamModal(false)
      setErrorMsg(null)
    },
    onError: (err: Error) => {
      setErrorMsg(err.message || 'Could not switch camera source.')
    },
  })

  const currentCam = data?.current
  const activeDevice = data?.cameras?.find((c) => c.is_active)
  const isStreamActive = currentCam?.type === 'stream' || Boolean(currentCam?.stream_url)

  const activeLabel = isStreamActive
    ? 'Phone Wi-Fi Stream'
    : activeDevice?.name || `Camera ${currentCam?.device_id ?? 0}`

  const handleDeviceSelect = (devId: number) => {
    setErrorMsg(null)
    switchMutation.mutate({ source_type: 'webcam', device_id: devId })
  }

  const handleStreamSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!streamUrl.trim()) return
    setErrorMsg(null)
    switchMutation.mutate({ source_type: 'stream', stream_url: streamUrl.trim() })
  }

  return (
    <div className="relative">
      {/* Trigger Pill */}
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-mono bg-bg-card border border-bg-border text-slate-200 hover:text-white hover:border-slate-500 transition-all shadow-2xs"
        title="Switch Camera Source"
      >
        {isStreamActive ? (
          <Wifi size={13} className="text-cyan-400" />
        ) : currentCam?.device_id === 1 ? (
          <Smartphone size={13} className="text-emerald-400" />
        ) : (
          <Camera size={13} className="text-slate-400" />
        )}
        <span className="max-w-[120px] truncate">{activeLabel}</span>
        {switchMutation.isPending ? (
          <Loader2 size={12} className="animate-spin text-cyan-400" />
        ) : (
          <ChevronDown size={12} className="opacity-60" />
        )}
      </button>

      {/* Dropdown Menu */}
      <AnimatePresence>
        {isOpen && (
          <>
            <div
              className="fixed inset-0 z-40"
              onClick={() => setIsOpen(false)}
            />
            <motion.div
              initial={{ opacity: 0, y: 4, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 4, scale: 0.98 }}
              transition={{ duration: 0.15 }}
              className="absolute right-0 top-full mt-1.5 w-64 rounded-xl bg-bg-surface border border-bg-border shadow-xl p-2 z-50 space-y-1 font-mono text-xs"
            >
              <div className="px-2 py-1 text-[10px] uppercase font-bold text-slate-500 tracking-wider">
                Video Input Sources
              </div>

              {errorMsg && (
                <div className="p-2 rounded bg-red-500/10 border border-red-500/30 text-red-400 text-[11px] flex items-center gap-1.5">
                  <AlertCircle size={12} className="shrink-0" />
                  <span>{errorMsg}</span>
                </div>
              )}

              {/* Detected Hardware Cameras */}
              {isLoading && (
                <div className="p-2 text-slate-500 text-[11px]">Detecting cameras...</div>
              )}

              {data?.cameras?.map((cam) => {
                const isSelected = cam.is_active && !isStreamActive
                return (
                  <button
                    key={cam.id}
                    onClick={() => handleDeviceSelect(cam.id)}
                    disabled={switchMutation.isPending}
                    className={`w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg transition-colors text-left ${
                      isSelected
                        ? 'bg-cyan-500/15 text-cyan-300 font-semibold border border-cyan-500/30'
                        : 'text-slate-300 hover:text-white hover:bg-bg-hover'
                    }`}
                  >
                    <div className="flex items-center gap-2 truncate">
                      {cam.id === 1 ? (
                        <Smartphone size={13} className="text-emerald-400 shrink-0" />
                      ) : (
                        <Camera size={13} className="text-slate-400 shrink-0" />
                      )}
                      <span className="truncate">{cam.name}</span>
                    </div>
                    {isSelected && <Check size={12} className="text-cyan-400 shrink-0" />}
                  </button>
                )
              })}

              <div className="pt-1 border-t border-bg-border/60">
                <button
                  onClick={() => {
                    setIsOpen(false)
                    setShowStreamModal(true)
                  }}
                  className={`w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg transition-colors text-left ${
                    isStreamActive
                      ? 'bg-cyan-500/15 text-cyan-300 font-semibold border border-cyan-500/30'
                      : 'text-slate-300 hover:text-white hover:bg-bg-hover'
                  }`}
                >
                  <div className="flex items-center gap-2 truncate">
                    <Wifi size={13} className="text-cyan-400 shrink-0" />
                    <span className="truncate">Wi-Fi Phone Stream (URL)</span>
                  </div>
                  {isStreamActive && <Check size={12} className="text-cyan-400 shrink-0" />}
                </button>
              </div>
            </motion.div>
          </>
        )}
      </AnimatePresence>

      {/* Wi-Fi Phone Stream Input Dialog */}
      <AnimatePresence>
        {showStreamModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-xs">
            <div className="card w-full max-w-md p-5 border border-slate-700 bg-bg-surface space-y-4">
              <div className="flex items-center justify-between border-b border-bg-border pb-2.5">
                <div className="flex items-center gap-2">
                  <Wifi size={16} className="text-cyan-400" />
                  <h3 className="text-sm font-bold text-white font-mono">Connect Phone Wi-Fi Camera</h3>
                </div>
                <button
                  onClick={() => setShowStreamModal(false)}
                  className="p-1 rounded text-slate-400 hover:text-white"
                >
                  <X size={16} />
                </button>
              </div>

              <p className="text-xs text-slate-400 leading-relaxed font-sans">
                Position your mobile phone high up in the classroom. Start an IP camera app (e.g.{' '}
                <strong>IP Webcam</strong> or <strong>DroidCam</strong>) and enter its video URL below:
              </p>

              <form onSubmit={handleStreamSubmit} className="space-y-3">
                <div className="space-y-1">
                  <label className="text-[11px] font-mono text-slate-400">Video Stream URL</label>
                  <input
                    type="text"
                    required
                    placeholder="http://192.168.1.50:8080/video"
                    value={streamUrl}
                    onChange={(e) => setStreamUrl(e.target.value)}
                    className="w-full px-3 py-2 text-xs bg-bg-card border border-bg-border rounded-lg text-white font-mono placeholder-slate-600 focus:outline-none focus:border-cyan-500"
                  />
                  <span className="text-[10px] text-slate-500 font-mono block">
                    Example: http://192.168.1.15:8080/video or rtsp://...
                  </span>
                </div>

                {errorMsg && (
                  <div className="p-2 rounded bg-red-500/10 border border-red-500/30 text-red-400 text-xs flex items-center gap-1.5">
                    <AlertCircle size={12} className="shrink-0" />
                    <span>{errorMsg}</span>
                  </div>
                )}

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setShowStreamModal(false)}
                    className="px-3 py-1.5 rounded-lg border border-bg-border text-xs text-slate-400 hover:text-white font-mono"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={switchMutation.isPending || !streamUrl.trim()}
                    className="px-4 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white font-mono text-xs font-semibold flex items-center gap-1.5 transition-all shadow-sm"
                  >
                    {switchMutation.isPending && <Loader2 size={12} className="animate-spin" />}
                    <span>Connect & Stream</span>
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}
      </AnimatePresence>
    </div>
  )
}
