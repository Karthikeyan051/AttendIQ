/**
 * Layout — Root app shell with icon-rail sidebar + top bar.
 *
 * Sidebar: 64px collapsed → 220px expanded (hover or pin).
 * Top bar: mode toggles + session control.
 * Content: fills remaining space.
 */
import { useState, useCallback } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Radio, Grid3x3, TableProperties, Users,
  BarChart3, MessageSquare, Settings,
  GraduationCap, Briefcase, Bug, Play, Square,
  Wifi, WifiOff, ChevronRight, UserPlus
} from 'lucide-react'
import { useStore } from '../store'
import { api } from '../lib/api'
import EnrollDrawer from './EnrollDrawer'
import CameraSwitcher from './CameraSwitcher'
import ThemeSwitcher from './ThemeSwitcher'

const NAV_ITEMS = [
  { to: '/live',       icon: Radio,            label: 'Live Feed' },
  { to: '/seats',      icon: Grid3x3,          label: 'Seat Map' },
  { to: '/attendance', icon: TableProperties,  label: 'Attendance' },
  { to: '/students',   icon: Users,            label: 'Roster & Faculty' },
  { to: '/reports',    icon: BarChart3,        label: 'Reports' },
  { to: '/chat',       icon: MessageSquare,    label: 'Qwen AI' },
  { to: '/settings',   icon: Settings,         label: 'Settings' },
]

export default function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [pinned, setPinned] = useState(false)

  const { wsConnected, appMode, debugMode, sessionActive, overlayMode,
          setAppMode, toggleDebug, setSessionActive, setOverlayMode, setEnrollDrawerOpen } = useStore()

  const expanded = sidebarOpen || pinned

  const handleSessionToggle = useCallback(async () => {
    try {
      if (sessionActive) {
        await api.session.end()
        setSessionActive(false)
      } else {
        await api.session.start()
        setSessionActive(true)
      }
    } catch (e) {
      console.error('Session toggle failed:', e)
    }
  }, [sessionActive, setSessionActive])

  const handleModeToggle = useCallback(async () => {
    const next = appMode === 'college' ? 'office' : 'college'
    setAppMode(next)
    try { await api.settings.setMode(next) } catch {}
  }, [appMode, setAppMode])

  const cycleOverlay = useCallback(async () => {
    const modes = ['brackets', 'box', 'silhouette'] as const
    const next = modes[(modes.indexOf(overlayMode) + 1) % modes.length]
    setOverlayMode(next)
    try { await api.settings.setOverlay(next) } catch {}
  }, [overlayMode, setOverlayMode])

  return (
    <div className="flex h-full w-full overflow-hidden bg-bg-base">

      {/* ── Sidebar ────────────────────────────────────────────── */}
      <motion.aside
        animate={{ width: expanded ? 220 : 64 }}
        transition={{ duration: 0.2, ease: [0.4, 0, 0.2, 1] }}
        className="relative z-20 flex flex-col bg-bg-surface border-r border-bg-border shrink-0 overflow-hidden"
        onMouseEnter={() => setSidebarOpen(true)}
        onMouseLeave={() => !pinned && setSidebarOpen(false)}
      >
        {/* Logo / brand */}
        <div className="flex items-center gap-3 px-4 py-5 border-b border-bg-border">
          <div className="relative shrink-0 w-8 h-8 rounded-lg bg-state-confirmed/10 flex items-center justify-center">
            <div className="w-3 h-3 rounded-full bg-state-confirmed animate-pulse" />
          </div>
          <AnimatePresence>
            {expanded && (
              <motion.span
                initial={{ opacity: 0, x: -8 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.15 }}
                className="text-sm font-bold text-white whitespace-nowrap"
              >
                AI Attendance
              </motion.span>
            )}
          </AnimatePresence>
        </div>

        {/* Nav items */}
        <nav className="flex-1 py-4 space-y-1 px-2">
          {NAV_ITEMS.map(({ to, icon: Icon, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 px-2 py-2.5 rounded-lg transition-colors duration-150 group cursor-pointer ` +
                (isActive
                  ? 'bg-state-confirmed/10 text-state-confirmed'
                  : 'text-slate-400 hover:bg-bg-hover hover:text-white')
              }
            >
              {({ isActive }) => (
                <>
                  <Icon size={18} className="shrink-0" />
                  <AnimatePresence>
                    {expanded && (
                      <motion.span
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        className="text-sm font-medium whitespace-nowrap"
                      >
                        {label}
                      </motion.span>
                    )}
                  </AnimatePresence>
                  {isActive && !expanded && (
                    <div className="absolute left-0 w-0.5 h-6 bg-state-confirmed rounded-r" />
                  )}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        {/* Pin button */}
        <div className="p-2 border-t border-bg-border">
          <button
            onClick={() => setPinned(!pinned)}
            className={`flex items-center gap-2 w-full px-2 py-2 rounded-lg text-xs transition-colors ${
              pinned ? 'text-accent bg-accent/10' : 'text-slate-500 hover:text-white hover:bg-bg-hover'
            }`}
          >
            <ChevronRight size={14} className={`transition-transform ${pinned ? 'rotate-180' : ''}`} />
            {expanded && <span>Pin sidebar</span>}
          </button>
        </div>
      </motion.aside>

      {/* ── Main area ──────────────────────────────────────────── */}
      <div className="flex flex-col flex-1 overflow-hidden">

        {/* Top bar */}
        <header className="flex items-center gap-3 px-4 py-2 bg-bg-surface border-b border-bg-border shrink-0 z-10">

          {/* WS status */}
          <div className={`flex items-center gap-1.5 text-xs font-mono ${wsConnected ? 'text-state-confirmed' : 'text-state-unknown'}`}>
            {wsConnected ? <Wifi size={12} /> : <WifiOff size={12} />}
            <span>{wsConnected ? 'LIVE' : 'OFFLINE'}</span>
          </div>

          <div className="flex-1" />

          {/* Overlay mode picker */}
          <button
            onClick={cycleOverlay}
            className="px-2.5 py-1 rounded text-xs font-mono bg-bg-card border border-bg-border text-slate-300 hover:border-accent hover:text-accent transition-colors"
            title="Cycle overlay mode"
          >
            [{overlayMode}]
          </button>

          {/* College / Office toggle */}
          <div className="flex rounded-lg overflow-hidden border border-bg-border text-xs font-medium">
            {(['college', 'office'] as const).map((mode) => (
              <button
                key={mode}
                onClick={handleModeToggle}
                className={`flex items-center gap-1.5 px-3 py-1.5 capitalize transition-colors ${
                  appMode === mode
                    ? 'bg-accent text-white'
                    : 'text-slate-400 hover:text-white bg-bg-card'
                }`}
              >
                {mode === 'college' ? <GraduationCap size={12} /> : <Briefcase size={12} />}
                {mode}
              </button>
            ))}
          </div>

          {/* Debug toggle */}
          <button
            onClick={toggleDebug}
            className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
              debugMode
                ? 'bg-state-uncertain/10 border-state-uncertain text-state-uncertain'
                : 'border-bg-border text-slate-500 hover:text-white hover:border-slate-500'
            }`}
          >
            <Bug size={12} />
            Debug
          </button>

          {/* Camera switcher */}
          <CameraSwitcher />

          {/* Theme switcher */}
          <ThemeSwitcher />

          {/* Quick Enroll button */}
          <button
            onClick={() => setEnrollDrawerOpen(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white shadow-sm transition-all"
          >
            <UserPlus size={13} />
            <span>+ Quick Enroll</span>
          </button>

          {/* Session button */}
          <motion.button
            whileTap={{ scale: 0.96 }}
            onClick={handleSessionToggle}
            className={`flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
              sessionActive
                ? 'bg-state-unknown/10 border border-state-unknown text-state-unknown hover:bg-state-unknown/20'
                : 'bg-state-confirmed text-black hover:bg-state-confirmed/90'
            }`}
          >
            {sessionActive ? <><Square size={10} /> End Session</> : <><Play size={10} /> Start Session</>}
          </motion.button>
        </header>

        {/* Page content */}
        <main className="flex-1 overflow-hidden">
          <Outlet />
        </main>
      </div>

      {/* Global Slide-Over Biometric Drawer */}
      <EnrollDrawer />
    </div>
  )
}
