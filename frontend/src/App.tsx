import { useEffect } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useStore } from './store'
import Layout from './components/Layout'
import LiveFeedPage   from './pages/LiveFeed'
import SeatsPage      from './pages/Seats'
import AttendancePage from './pages/Attendance'
import StudentsPage   from './pages/Students'
import ReportsPage    from './pages/Reports'
import ChatPage       from './pages/Chat'
import SettingsPage   from './pages/Settings'

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 5_000, retry: 1 } },
})

export default function App() {
  const theme = useStore((s) => s.theme)

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
  }, [theme])

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Navigate to="/live" replace />} />
            <Route path="/live"       element={<LiveFeedPage />} />
            <Route path="/seats"      element={<SeatsPage />} />
            <Route path="/attendance" element={<AttendancePage />} />
            <Route path="/students"   element={<StudentsPage />} />
            <Route path="/reports"    element={<ReportsPage />} />
            <Route path="/chat"       element={<ChatPage />} />
            <Route path="/settings"   element={<SettingsPage />} />
            <Route path="*"           element={<Navigate to="/live" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
