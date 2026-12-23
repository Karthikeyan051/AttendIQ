/**
 * Live Feed Studio Page — Full-Scale 30 FPS Video Stage
 * with Floating Slide-Out Telemetry Drawer (Toggleable via Tab key or header button).
 * Preserves 100% video feed dimensions without layout squeezing.
 */
import { useRef, useEffect, useCallback } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { Points, PointMaterial } from '@react-three/drei'
import * as THREE from 'three'
import { motion, AnimatePresence } from 'framer-motion'
import {
  SlidersHorizontal,
  X,
  Play,
  Square,
  Download,
  UserPlus,
  Compass,
  GraduationCap,
  Briefcase,
} from 'lucide-react'
import { useStore } from '../store'
import { useWebSocket } from '../hooks/useWebSocket'
import { api } from '../lib/api'
import type { EntityModel } from '../types'

// ── Ambient background particles ─────────────────────────────────────────────
function ParticleField() {
  const ref = useRef<THREE.Points>(null!)
  const count = 350
  const positions = new Float32Array(
    Array.from({ length: count * 3 }, () => (Math.random() - 0.5) * 10)
  )

  useFrame((_, delta) => {
    if (ref.current) {
      ref.current.rotation.y += delta * 0.03
      ref.current.rotation.x += delta * 0.008
    }
  })

  return (
    <Points ref={ref} positions={positions} stride={3} frustumCulled={false}>
      <PointMaterial
        transparent
        color="#10b981"
        size={0.02}
        sizeAttenuation
        depthWrite={false}
        opacity={0.3}
      />
    </Points>
  )
}

// ── Tactical Canvas Overlay Drawing ──────────────────────────────────────────
function drawBrackets(
  ctx: CanvasRenderingContext2D,
  x1: number, y1: number, x2: number, y2: number,
  color: string,
  len = 22
) {
  ctx.strokeStyle = color
  ctx.lineWidth = 2.5
  ctx.lineCap = 'round'
  const L = Math.min(len, (x2 - x1) / 3, (y2 - y1) / 3)
  ctx.beginPath()
  // Top-left
  ctx.moveTo(x1 + L, y1); ctx.lineTo(x1, y1); ctx.lineTo(x1, y1 + L)
  // Top-right
  ctx.moveTo(x2 - L, y1); ctx.lineTo(x2, y1); ctx.lineTo(x2, y1 + L)
  // Bottom-left
  ctx.moveTo(x1 + L, y2); ctx.lineTo(x1, y2); ctx.lineTo(x1, y2 - L)
  // Bottom-right
  ctx.moveTo(x2 - L, y2); ctx.lineTo(x2, y2); ctx.lineTo(x2, y2 - L)
  ctx.stroke()
}

function drawBox(
  ctx: CanvasRenderingContext2D,
  x1: number, y1: number, x2: number, y2: number,
  color: string
) {
  ctx.strokeStyle = color
  ctx.lineWidth = 2
  ctx.strokeRect(x1, y1, x2 - x1, y2 - y1)
}

function drawLabel(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number, y: number,
  color: string,
  debug: boolean,
  confidence: number
) {
  const display = debug ? `${text} [${(confidence * 100).toFixed(0)}%]` : text
  ctx.font = '600 12px "JetBrains Mono", monospace'
  const tw = ctx.measureText(display).width
  const pad = 6
  const h = 20

  ctx.fillStyle = color + 'e6'
  ctx.beginPath()
  ctx.roundRect(x, y - h, tw + pad * 2, h, 3)
  ctx.fill()

  ctx.fillStyle = '#000000'
  ctx.fillText(display, x + pad, y - 5)
}

function drawOverlays(
  ctx: CanvasRenderingContext2D,
  entities: EntityModel[],
  overlayMode: string,
  debugMode: boolean,
  scaleX: number,
  scaleY: number
) {
  ctx.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height)

  for (const e of entities) {
    const [ex1, ey1, ex2, ey2] = e.bbox
    const x1 = ex1 * scaleX, y1 = ey1 * scaleY
    const x2 = ex2 * scaleX, y2 = ey2 * scaleY
    const isStaff = e.role === 'staff'
    const color = isStaff ? '#00b4d8' : e.color_hex

    if (overlayMode === 'box') {
      drawBox(ctx, x1, y1, x2, y2, color)
    } else {
      drawBrackets(ctx, x1, y1, x2, y2, color)
    }

    // Role-specific badge
    let label = 'Unknown'
    if (e.person_name) {
      if (isStaff) {
        const deptTag = e.department ? ` (${e.department})` : ''
        label = `[Faculty] ${e.person_name}${deptTag}`
      } else {
        const seatTag = e.seat_id ? `[S${e.seat_id}] ` : ''
        label = `${seatTag}${e.person_name}`
      }
    }

    const labelY = y1 > 25 ? y1 : y2 + 20
    drawLabel(ctx, label, x1, labelY, color, debugMode, e.recognition_confidence)
  }
}

// ── 2D Spatial Classroom Mini-Radar ──────────────────────────────────────────
function SpatialMiniRadar({ entities }: { entities: EntityModel[] }) {
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const w = canvas.width
    const h = canvas.height
    ctx.clearRect(0, 0, w, h)

    // Floor grid
    ctx.strokeStyle = '#1e2430'
    ctx.lineWidth = 1
    for (let x = 0; x <= w; x += 25) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke()
    }
    for (let y = 0; y <= h; y += 20) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke()
    }

    // Front Blackboard wall
    ctx.fillStyle = '#064e3b'
    ctx.fillRect(w * 0.15, 6, w * 0.7, 5)
    ctx.fillStyle = '#94a3b8'
    ctx.font = '700 8px "JetBrains Mono", monospace'
    ctx.textAlign = 'center'
    ctx.fillText('BLACKBOARD', w * 0.5, 18)

    // Faculty Dais / Podium zone
    ctx.strokeStyle = '#00b4d8'
    ctx.lineWidth = 1.5
    ctx.strokeRect(w * 0.4, 24, w * 0.2, 16)
    ctx.fillStyle = '#00b4d8'
    ctx.fillText('PODIUM', w * 0.5, 36)

    // Draw active positions
    for (const e of entities) {
      if (!e.is_confirmed || !e.person_name) continue
      const isStaff = e.role === 'staff'
      const [bx1, by1, bx2, by2] = e.bbox
      const cx = (bx1 + bx2) / 2
      const cy = (by1 + by2) / 2

      // Map to radar coordinates
      let rx = (cx / 640) * w
      let ry = 48 + (cy / 480) * (h - 54)
      if (isStaff) {
        rx = w * 0.5
        ry = 32
      }

      ctx.beginPath()
      ctx.arc(rx, ry, isStaff ? 5 : 4, 0, Math.PI * 2)
      ctx.fillStyle = isStaff ? '#00b4d8' : '#10b981'
      ctx.fill()
      ctx.strokeStyle = '#ffffff'
      ctx.lineWidth = 1
      ctx.stroke()
    }
  }, [entities])

  return (
    <div className="rounded-lg border border-bg-border bg-bg-card/70 p-2.5 space-y-2">
      <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
        <span className="flex items-center gap-1.5 font-semibold text-white">
          <Compass size={13} className="text-cyan-400" /> Spatial Radar
        </span>
        <span className="text-[10px] text-slate-500">Live Top-Down</span>
      </div>
      <canvas
        ref={canvasRef}
        width={340}
        height={130}
        className="w-full h-[120px] rounded bg-[#090b0e] border border-bg-border/60"
      />
    </div>
  )
}

// ── Slide-Out Studio Telemetry Drawer ─────────────────────────────────────────
function StudioTelemetryDrawer({
  isOpen,
  onClose,
}: {
  isOpen: boolean
  onClose: () => void
}) {
  const entities = useStore((s) => s.entities)
  const sessionActive = useStore((s) => s.sessionActive)
  const setSessionActive = useStore((s) => s.setSessionActive)
  const setEnrollOpen = useStore((s) => s.setEnrollDrawerOpen)

  const staffMembers = entities.filter((e) => e.role === 'staff' && e.is_confirmed)
  const students = entities.filter((e) => e.role !== 'staff' && e.is_confirmed)
  const facultyLeader = staffMembers[0]

  const handleSessionToggle = async () => {
    try {
      if (sessionActive) {
        await api.session.end()
        setSessionActive(false)
      } else {
        await api.session.start()
        setSessionActive(true)
      }
    } catch (e) {
      console.error(e)
    }
  }

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-y-0 right-0 z-40 flex">
          {/* Subtle click-outside backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/40 backdrop-blur-2xs"
          />

          <motion.div
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', damping: 26, stiffness: 300 }}
            className="relative z-10 w-96 bg-bg-surface/95 border-l border-bg-border h-full flex flex-col shadow-2xl backdrop-blur-md overflow-hidden"
          >
            {/* Drawer Header */}
            <div className="flex items-center justify-between p-3.5 border-b border-bg-border shrink-0">
              <div className="flex items-center gap-2">
                <SlidersHorizontal size={15} className="text-cyan-400" />
                <h3 className="text-xs font-bold font-mono tracking-wider text-white uppercase">
                  Classroom Telemetry
                </h3>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-[10px] font-mono text-slate-500 bg-bg-card px-1.5 py-0.5 rounded border border-bg-border">
                  Tab
                </span>
                <button
                  onClick={onClose}
                  className="p-1 rounded text-slate-400 hover:text-white hover:bg-bg-card transition-colors"
                >
                  <X size={15} />
                </button>
              </div>
            </div>

            {/* Content Container */}
            <div className="flex-1 overflow-y-auto p-3.5 space-y-3.5">
              {/* 1. Pinned Faculty Rostrum Card */}
              <div className="rounded-lg border border-cyan-500/30 bg-cyan-950/20 p-3 relative overflow-hidden">
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-lg bg-cyan-500/20 border border-cyan-500/40 flex items-center justify-center text-cyan-300 font-bold text-sm">
                      {facultyLeader ? facultyLeader.person_name?.[0]?.toUpperCase() : 'F'}
                    </div>
                    <div>
                      <div className="text-xs font-bold text-white flex items-center gap-1.5">
                        <Briefcase size={12} className="text-cyan-400" />
                        {facultyLeader ? facultyLeader.person_name : 'No Faculty on Dais'}
                      </div>
                      <div className="text-[10px] text-slate-400 mt-0.5">
                        {facultyLeader
                          ? `${facultyLeader.position || 'Faculty'} · ${facultyLeader.department || 'Academic Dept'}`
                          : 'Teacher podium currently vacant'}
                      </div>
                    </div>
                  </div>
                  <span
                    className={`px-1.5 py-0.5 rounded text-[9px] font-mono uppercase tracking-wider border ${
                      facultyLeader
                        ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40 animate-pulse'
                        : 'bg-slate-800 text-slate-400 border-slate-700'
                    }`}
                  >
                    {facultyLeader ? 'At Blackboard' : 'Vacant'}
                  </span>
                </div>
              </div>

              {/* 2. Spatial Mini-Radar */}
              <SpatialMiniRadar entities={entities} />

              {/* 3. Classroom Attendance Ledger */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
                  <span className="flex items-center gap-1.5 font-semibold text-white">
                    <GraduationCap size={13} className="text-emerald-400" />
                    Attendee Ledger ({students.length})
                  </span>
                  <span className="text-[10px] text-slate-500">Live Telemetry</span>
                </div>

                <div className="rounded-lg border border-bg-border bg-bg-card/40 overflow-hidden">
                  <div className="grid grid-cols-12 text-[10px] font-mono text-slate-500 bg-bg-card/80 px-2 py-1.5 border-b border-bg-border">
                    <span className="col-span-2">SEAT</span>
                    <span className="col-span-6">NAME</span>
                    <span className="col-span-2">STATE</span>
                    <span className="col-span-2 text-right">CONF</span>
                  </div>

                  <div className="max-h-52 overflow-y-auto divide-y divide-bg-border/40">
                    {students.length === 0 ? (
                      <div className="p-4 text-center text-xs text-slate-500 font-mono">
                        No students anchored at desks
                      </div>
                    ) : (
                      students.map((st) => (
                        <div
                          key={st.track_id}
                          className="grid grid-cols-12 items-center text-xs font-mono px-2 py-1.5 hover:bg-bg-card/50 transition-colors"
                        >
                          <span className="col-span-2 text-emerald-400 font-bold">
                            {st.seat_id ? `#S${st.seat_id}` : '—'}
                          </span>
                          <span className="col-span-6 text-slate-200 truncate pr-1" title={st.person_name || ''}>
                            {st.person_name}
                          </span>
                          <span className="col-span-2 text-[10px] uppercase text-slate-400">
                            {st.seat_id ? 'Desk' : 'Active'}
                          </span>
                          <span className="col-span-2 text-right text-[11px] text-slate-300">
                            {(st.recognition_confidence * 100).toFixed(0)}%
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </div>

            {/* Bottom Actions Bar */}
            <div className="p-3 border-t border-bg-border bg-bg-card/60 space-y-2 shrink-0">
              <div className="grid grid-cols-2 gap-2">
                <button
                  onClick={handleSessionToggle}
                  className={`py-2 px-3 rounded-md text-xs font-semibold flex items-center justify-center gap-1.5 border transition-all ${
                    sessionActive
                      ? 'bg-red-500/20 border-red-500 text-red-400 hover:bg-red-500/30'
                      : 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-sm'
                  }`}
                >
                  {sessionActive ? <Square size={13} /> : <Play size={13} />}
                  <span>{sessionActive ? 'End Session' : 'Start Session'}</span>
                </button>

                <a
                  href={api.attendance.exportCsv()}
                  download="attendance.csv"
                  className="py-2 px-3 rounded-md text-xs font-semibold flex items-center justify-center gap-1.5 border border-bg-border bg-bg-card text-slate-300 hover:text-white hover:bg-slate-800 transition-all text-center"
                >
                  <Download size={13} />
                  <span>Export CSV</span>
                </a>
              </div>

              <button
                onClick={() => {
                  onClose()
                  setEnrollOpen(true)
                }}
                className="w-full py-2 px-3 rounded-md text-xs font-semibold flex items-center justify-center gap-1.5 border border-cyan-500/40 bg-cyan-500/10 text-cyan-300 hover:bg-cyan-500/20 transition-all"
              >
                <UserPlus size={13} />
                <span>+ Enroll Person (Webcam)</span>
              </button>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  )
}

// ── Main Video Canvas Component ──────────────────────────────────────────────
function VideoCanvas() {
  const videoRef = useRef<HTMLCanvasElement>(null)
  const overlayRef = useRef<HTMLCanvasElement>(null)
  const entitiesRef = useRef<EntityModel[]>([])
  const rafRef = useRef<number>(0)

  const { latestBitmap } = useWebSocket()
  const overlayMode = useStore((s) => s.overlayMode)
  const debugMode = useStore((s) => s.debugMode)
  const entities = useStore((s) => s.entities)

  useEffect(() => {
    entitiesRef.current = entities
  }, [entities])

  const renderLoop = useCallback(() => {
    const vc = videoRef.current
    const oc = overlayRef.current
    if (!vc || !oc) {
      rafRef.current = requestAnimationFrame(renderLoop)
      return
    }

    const vctx = vc.getContext('2d')
    const octx = oc.getContext('2d')
    if (!vctx || !octx) {
      rafRef.current = requestAnimationFrame(renderLoop)
      return
    }

    const bmp = latestBitmap.current
    if (bmp) {
      vctx.drawImage(bmp, 0, 0, vc.width, vc.height)
      const scaleX = vc.width / bmp.width
      const scaleY = vc.height / bmp.height
      drawOverlays(octx, entitiesRef.current, overlayMode, debugMode, scaleX, scaleY)
    }

    rafRef.current = requestAnimationFrame(renderLoop)
  }, [overlayMode, debugMode, latestBitmap])

  useEffect(() => {
    rafRef.current = requestAnimationFrame(renderLoop)
    return () => cancelAnimationFrame(rafRef.current)
  }, [renderLoop])

  return (
    <div className="relative w-full h-full bg-black">
      <canvas
        ref={videoRef}
        width={1280}
        height={720}
        className="absolute inset-0 w-full h-full object-contain"
      />
      <canvas
        ref={overlayRef}
        width={1280}
        height={720}
        className="absolute inset-0 w-full h-full object-contain pointer-events-none"
      />
    </div>
  )
}

// ── Top HUD Telemetry Bar ────────────────────────────────────────────────────
function HUD({ onToggleDrawer }: { onToggleDrawer: () => void }) {
  const stats = useStore((s) => s.stats)
  const wsConnected = useStore((s) => s.wsConnected)
  const overlayMode = useStore((s) => s.overlayMode)
  const setOverlayMode = useStore((s) => s.setOverlayMode)
  const setEnrollOpen = useStore((s) => s.setEnrollDrawerOpen)

  const cycleOverlay = () => {
    const next = overlayMode === 'brackets' ? 'box' : 'brackets'
    setOverlayMode(next)
    api.settings.setOverlay(next).catch(() => {})
  }

  return (
    <div className="absolute top-0 inset-x-0 glass flex items-center justify-between px-4 py-2 z-20 border-b border-bg-border/60">
      {/* Telemetry counters */}
      <div className="flex items-center gap-6">
        <div className="flex items-center gap-2">
          <div
            className={`w-2 h-2 rounded-full ${
              wsConnected ? 'bg-emerald-500 animate-pulse' : 'bg-red-500'
            }`}
          />
          <span className="text-xs font-mono font-bold text-white">
            FPS <span className="text-emerald-400">{stats.fps.toFixed(1)}</span>
          </span>
        </div>

        <div className="hidden sm:flex items-center gap-4 text-xs font-mono text-slate-400">
          <span>
            Present: <strong className="text-white">{stats.present_count}</strong>
          </span>
          <span>
            In Room: <strong className="text-cyan-400">{stats.total_in_room}</strong>
          </span>
          <span>
            At Desks: <strong className="text-amber-400">{stats.active_desks}</strong>
          </span>
        </div>

        {/* Faculty badge */}
        {stats.faculty_present ? (
          <div className="hidden md:flex items-center gap-1.5 px-2 py-0.5 rounded bg-cyan-500/15 border border-cyan-500/40 text-[11px] font-mono text-cyan-300">
            <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
            <span>[Dais] {stats.faculty_name}</span>
          </div>
        ) : (
          <div className="hidden md:flex items-center gap-1.5 px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-[10px] font-mono text-slate-400">
            <span>Dais Vacant</span>
          </div>
        )}
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-2">
        {/* Overlay toggle */}
        <button
          onClick={cycleOverlay}
          className="px-2.5 py-1 rounded text-xs font-mono bg-bg-card border border-bg-border text-slate-300 hover:text-white hover:bg-slate-800 transition-colors"
        >
          [{overlayMode}]
        </button>

        {/* Quick Enroll Button */}
        <button
          onClick={() => setEnrollOpen(true)}
          className="flex items-center gap-1.5 px-3 py-1 rounded text-xs font-medium bg-emerald-600 hover:bg-emerald-500 text-white transition-colors shadow-sm"
        >
          <UserPlus size={13} />
          <span className="hidden sm:inline">Enroll Person</span>
        </button>

        {/* Open Telemetry Drawer Trigger */}
        <button
          onClick={onToggleDrawer}
          className="flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-mono bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 hover:bg-cyan-500/25 transition-colors"
        >
          <SlidersHorizontal size={13} />
          <span className="hidden sm:inline">Telemetry</span>
          <span className="text-[10px] opacity-60">Tab</span>
        </button>
      </div>
    </div>
  )
}

// ── Main Page Component ──────────────────────────────────────────────────────
export default function LiveFeedPage() {
  const drawerOpen = useStore((s) => s.telemetryDrawerOpen)
  const toggleDrawer = useStore((s) => s.toggleTelemetryDrawer)
  const setDrawerOpen = useStore((s) => s.setTelemetryDrawerOpen)

  // Hotkey: Tab toggles telemetry drawer
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Tab' && !e.ctrlKey && !e.metaKey && !e.altKey) {
        // Prevent default tab focus cycling if user wants drawer
        if ((e.target as HTMLElement).tagName !== 'INPUT') {
          e.preventDefault()
          toggleDrawer()
        }
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [toggleDrawer])

  return (
    <div className="relative h-full w-full overflow-hidden bg-bg-base">
      {/* 3D ambient particle field */}
      <div className="r3f-canvas">
        <Canvas camera={{ position: [0, 0, 5], fov: 60 }}>
          <ParticleField />
        </Canvas>
      </div>

      {/* 100% Full-sized Video Stage */}
      <div className="relative z-10 h-full w-full">
        <VideoCanvas />
        <HUD onToggleDrawer={() => setDrawerOpen(true)} />
      </div>

      {/* Slide-out Telemetry Drawer */}
      <StudioTelemetryDrawer
        isOpen={drawerOpen}
        onClose={() => setDrawerOpen(false)}
      />
    </div>
  )
}
