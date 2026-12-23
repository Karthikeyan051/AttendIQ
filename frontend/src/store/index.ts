import { create } from 'zustand'
import type { EntityModel, StatsModel, ChatMessage, AppSettings } from '../types'

interface AppStore {
  // Pipeline state (from WebSocket)
  entities: EntityModel[]
  stats: StatsModel
  wsConnected: boolean
  latestFrameUrl: string | null

  // Settings
  overlayMode: 'brackets' | 'box' | 'silhouette'
  appMode: 'college' | 'office'
  debugMode: boolean
  sessionActive: boolean
  theme: 'vibrant' | 'dark' | 'daylight'
  setTheme: (theme: 'vibrant' | 'dark' | 'daylight') => void

  // Drawers
  enrollDrawerOpen: boolean
  telemetryDrawerOpen: boolean

  // Chat
  messages: ChatMessage[]
  chatStreaming: boolean

  // Actions
  setEntities: (entities: EntityModel[]) => void
  setStats: (stats: StatsModel) => void
  setWsConnected: (connected: boolean) => void
  setLatestFrameUrl: (url: string | null) => void
  setOverlayMode: (mode: 'brackets' | 'box' | 'silhouette') => void
  setAppMode: (mode: 'college' | 'office') => void
  toggleDebug: () => void
  setSessionActive: (active: boolean) => void
  setEnrollDrawerOpen: (open: boolean) => void
  setTelemetryDrawerOpen: (open: boolean) => void
  toggleTelemetryDrawer: () => void
  addMessage: (msg: ChatMessage) => void
  appendToLastMessage: (token: string) => void
  setChatStreaming: (s: boolean) => void
  applySettings: (s: Partial<AppSettings>) => void
}

const DEFAULT_STATS: StatsModel = {
  fps: 0,
  present_count: 0,
  total_in_room: 0,
  active_desks: 0,
  session_active: false,
  app_mode: 'college',
  overlay_mode: 'brackets',
  debug_mode: false,
}

export const useStore = create<AppStore>((set) => ({
  entities: [],
  stats: DEFAULT_STATS,
  wsConnected: false,
  latestFrameUrl: null,

  overlayMode: 'brackets',
  appMode: 'college',
  debugMode: false,
  sessionActive: false,
  theme: (localStorage.getItem('ai_attendance_theme') as 'vibrant' | 'dark' | 'daylight') || 'vibrant',

  enrollDrawerOpen: false,
  telemetryDrawerOpen: false,

  messages: [],
  chatStreaming: false,

  setEntities: (entities) => set({ entities }),
  setStats: (stats) => set({ stats, sessionActive: stats.session_active }),
  setWsConnected: (wsConnected) => set({ wsConnected }),
  setLatestFrameUrl: (latestFrameUrl) => set({ latestFrameUrl }),
  setOverlayMode: (overlayMode) => set({ overlayMode }),
  setAppMode: (appMode) => set({ appMode }),
  toggleDebug: () => set((s) => ({ debugMode: !s.debugMode })),
  setSessionActive: (sessionActive) => set({ sessionActive }),
  setTheme: (theme) => {
    localStorage.setItem('ai_attendance_theme', theme)
    document.documentElement.setAttribute('data-theme', theme)
    set({ theme })
  },
  setEnrollDrawerOpen: (enrollDrawerOpen) => set({ enrollDrawerOpen }),
  setTelemetryDrawerOpen: (telemetryDrawerOpen) => set({ telemetryDrawerOpen }),
  toggleTelemetryDrawer: () => set((s) => ({ telemetryDrawerOpen: !s.telemetryDrawerOpen })),

  addMessage: (msg) => set((s) => ({ messages: [...s.messages, msg] })),
  appendToLastMessage: (token) =>
    set((s) => {
      const msgs = [...s.messages]
      if (msgs.length === 0) return s
      const last = msgs[msgs.length - 1]
      msgs[msgs.length - 1] = { ...last, content: last.content + token }
      return { messages: msgs }
    }),
  setChatStreaming: (chatStreaming) => set({ chatStreaming }),

  applySettings: (settings) =>
    set((s) => ({
      overlayMode: (settings.overlay_mode as typeof s.overlayMode) ?? s.overlayMode,
      appMode: (settings.app_mode as typeof s.appMode) ?? s.appMode,
      debugMode: settings.debug_mode ?? s.debugMode,
    })),
}))
