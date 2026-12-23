/**
 * Students & Faculty Management Page
 * Supports viewing, filtering by role (Student vs Staff), and in-browser
 * webcam enrollment with 5-angle biometric capture.
 */
import { useState, useRef, useEffect, useCallback } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Users,
  GraduationCap,
  Briefcase,
  Plus,
  Trash2,
  CheckCircle2,
  AlertCircle,
  Camera,
  RotateCcw,
  X,
  Search,
  Check,
} from 'lucide-react'
import { api } from '../lib/api'
import type { StudentInfo, EnrollPersonPayload } from '../types'

const ANGLE_GUIDES = [
  { label: 'Frontal', desc: 'Look directly at camera' },
  { label: 'Left Angle', desc: 'Turn head 20° left' },
  { label: 'Right Angle', desc: 'Turn head 20° right' },
  { label: 'Tilt Up', desc: 'Tilt head 15° upward' },
  { label: 'Tilt Down', desc: 'Tilt head 15° downward' },
]

// ─────────────────────────────────────────────────────────────────────────────
// Person Card
// ─────────────────────────────────────────────────────────────────────────────

function PersonCard({
  person,
  onDelete,
}: {
  person: StudentInfo
  onDelete: () => void
}) {
  const [confirmDelete, setConfirmDelete] = useState(false)
  const isStaff = person.role === 'staff'
  const quality =
    person.quality_scores && person.quality_scores.length > 0
      ? person.quality_scores.reduce((a, b) => a + b, 0) / person.quality_scores.length
      : null

  const accentColor = isStaff ? 'border-cyan-500/40 text-cyan-400 bg-cyan-500/10' : 'border-state-confirmed/40 text-state-confirmed bg-state-confirmed/10'
  const badgeColor = isStaff ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/30' : 'bg-state-confirmed/20 text-emerald-300 border-state-confirmed/30'

  return (
    <motion.div
      layout
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.9 }}
      whileHover={{ y: -3 }}
      transition={{ type: 'spring', stiffness: 300, damping: 25 }}
      className="card p-4 flex flex-col gap-3 relative overflow-hidden group border border-bg-border hover:border-slate-700 transition-all"
    >
      {/* Top Banner & Role Badge */}
      <div className="flex items-start justify-between">
        <div className={`w-12 h-12 rounded-xl border flex items-center justify-center font-bold text-lg ${accentColor}`}>
          {person.name ? person.name[0].toUpperCase() : '?'}
        </div>
        <div className={`px-2 py-0.5 rounded-full text-[10px] font-mono uppercase tracking-wider border ${badgeColor}`}>
          {isStaff ? 'Staff' : 'Student'}
        </div>
      </div>

      {/* Name and Designation */}
      <div>
        <div className="font-semibold text-white text-sm truncate" title={person.name}>
          {person.name}
        </div>
        <div className="text-xs text-slate-400 truncate mt-0.5">
          {person.position || (isStaff ? 'Faculty Member' : 'Student')}
        </div>
        {person.department && (
          <div className="text-[11px] text-slate-500 truncate mt-0.5">
            {person.department}
          </div>
        )}
      </div>

      {/* Meta tags: Angle count & Quality */}
      <div className="pt-2 border-t border-bg-border/60 flex items-center justify-between text-xs">
        <div className="flex items-center gap-1.5 text-slate-400">
          {person.angle_count >= 5 ? (
            <CheckCircle2 size={13} className="text-state-confirmed" />
          ) : (
            <AlertCircle size={13} className="text-state-uncertain" />
          )}
          <span>{person.angle_count} angles</span>
        </div>

        {quality !== null && (
          <div className="font-mono text-[11px] text-slate-400">
            q: <span className="text-white">{(quality * 100).toFixed(0)}%</span>
          </div>
        )}
      </div>

      {/* Delete / Confirm Action */}
      <div className="mt-auto pt-1">
        {confirmDelete ? (
          <div className="flex gap-2">
            <button
              onClick={onDelete}
              className="flex-1 py-1 text-xs rounded bg-state-unknown/20 border border-state-unknown text-state-unknown hover:bg-state-unknown/30 transition-colors font-medium"
            >
              Confirm
            </button>
            <button
              onClick={() => setConfirmDelete(false)}
              className="flex-1 py-1 text-xs rounded bg-bg-card border border-bg-border text-slate-400 hover:text-white transition-colors"
            >
              Cancel
            </button>
          </div>
        ) : (
          <button
            onClick={() => setConfirmDelete(true)}
            className="flex items-center gap-1 text-[11px] text-slate-500 hover:text-state-unknown transition-colors opacity-70 group-hover:opacity-100"
          >
            <Trash2 size={11} /> Remove
          </button>
        )}
      </div>
    </motion.div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// In-Browser Biometric Enrollment Modal
// ─────────────────────────────────────────────────────────────────────────────

function EnrollModal({
  isOpen,
  onClose,
  onEnrolled,
}: {
  isOpen: boolean
  onClose: () => void
  onEnrolled: () => void
}) {
  const [name, setName] = useState('')
  const [role, setRole] = useState<'student' | 'staff'>('student')
  const [department, setDepartment] = useState('')
  const [position, setPosition] = useState('')
  const [rollOrId, setRollOrId] = useState('')
  const [snapshots, setSnapshots] = useState<string[]>([])
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const streamRef = useRef<MediaStream | null>(null)

  // Start webcam when modal opens
  useEffect(() => {
    if (!isOpen) {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop())
        streamRef.current = null
      }
      return
    }

    navigator.mediaDevices
      .getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
        audio: false,
      })
      .then((stream) => {
        streamRef.current = stream
        if (videoRef.current) {
          videoRef.current.srcObject = stream
          videoRef.current.play().catch(() => {})
        }
      })
      .catch((err) => {
        console.error('Camera access error:', err)
        setErrorMessage('Could not access camera. Please allow camera permissions.')
      })

    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop())
        streamRef.current = null
      }
    }
  }, [isOpen])

  // Capture current frame from video element
  const captureFrame = useCallback(() => {
    if (!videoRef.current || !canvasRef.current) return
    const video = videoRef.current
    const canvas = canvasRef.current

    canvas.width = video.videoWidth || 640
    canvas.height = video.videoHeight || 480
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
    const dataUrl = canvas.toDataURL('image/jpeg', 0.92)
    setSnapshots((prev) => [...prev, dataUrl])
  }, [])

  const handleResetSnapshots = () => {
    setSnapshots([])
    setErrorMessage(null)
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) {
      setErrorMessage('Please enter a name.')
      return
    }
    if (snapshots.length < 3) {
      setErrorMessage('Please capture at least 3 face angles (recommended: 5).')
      return
    }

    setIsSubmitting(true)
    setErrorMessage(null)

    const payload: EnrollPersonPayload = {
      name: name.trim(),
      role,
      department: department.trim(),
      position: position.trim(),
      roll_or_id: rollOrId.trim(),
      snapshots,
    }

    try {
      await api.students.enroll(payload)
      onEnrolled()
      onClose()
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Enrollment failed'
      setErrorMessage(msg)
    } finally {
      setIsSubmitting(false)
    }
  }

  if (!isOpen) return null

  const currentAngleIndex = Math.min(snapshots.length, ANGLE_GUIDES.length - 1)
  const currentAngleGuide = ANGLE_GUIDES[currentAngleIndex]

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fade-in">
      <div className="card w-full max-w-2xl max-h-[90vh] overflow-y-auto p-6 border border-slate-700 bg-bg-surface flex flex-col gap-5">
        {/* Header */}
        <div className="flex items-center justify-between pb-3 border-b border-bg-border">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-state-confirmed/10 border border-state-confirmed/30 flex items-center justify-center text-state-confirmed">
              <Camera size={18} />
            </div>
            <div>
              <h2 className="text-base font-bold text-white">Enroll New Person</h2>
              <p className="text-xs text-slate-400">Capture 5 face angles for accurate AI recognition</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-bg-card transition-colors"
          >
            <X size={18} />
          </button>
        </div>

        {errorMessage && (
          <div className="p-3 rounded-lg bg-state-unknown/10 border border-state-unknown/30 text-state-unknown text-xs flex items-center gap-2">
            <AlertCircle size={14} className="shrink-0" />
            <span>{errorMessage}</span>
          </div>
        )}

        {/* Video & Snapshots Section */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Live Camera View */}
          <div className="relative rounded-xl overflow-hidden bg-black border border-bg-border aspect-[4/3] flex items-center justify-center">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full h-full object-cover -scale-x-100"
            />
            {/* Guide overlay */}
            <div className="absolute inset-x-0 bottom-0 p-2.5 bg-gradient-to-t from-black/80 to-transparent flex flex-col items-center">
              <span className="text-xs font-semibold text-white">
                {snapshots.length < 5 ? `Angle ${snapshots.length + 1}: ${currentAngleGuide.label}` : 'All 5 Angles Captured!'}
              </span>
              <span className="text-[10px] text-slate-300">
                {snapshots.length < 5 ? currentAngleGuide.desc : 'Ready to submit'}
              </span>
            </div>
            <canvas ref={canvasRef} className="hidden" />
          </div>

          {/* Snapshots Column & Progress */}
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono text-slate-400">
                Progress: <strong className="text-white">{snapshots.length} / 5</strong>
              </span>
              {snapshots.length > 0 && (
                <button
                  type="button"
                  onClick={handleResetSnapshots}
                  className="flex items-center gap-1 text-[11px] text-slate-400 hover:text-state-unknown transition-colors"
                >
                  <RotateCcw size={11} /> Retake All
                </button>
              )}
            </div>

            {/* 5-slot snapshot gallery */}
            <div className="grid grid-cols-5 gap-1.5">
              {[0, 1, 2, 3, 4].map((idx) => {
                const img = snapshots[idx]
                return (
                  <div
                    key={idx}
                    className={`aspect-square rounded-lg border flex flex-col items-center justify-center relative overflow-hidden ${
                      img ? 'border-state-confirmed/50 bg-black' : 'border-bg-border bg-bg-card/50'
                    }`}
                  >
                    {img ? (
                      <>
                        <img src={img} alt={`Angle ${idx + 1}`} className="w-full h-full object-cover -scale-x-100" />
                        <div className="absolute top-1 right-1 bg-state-confirmed rounded-full p-0.5 text-black">
                          <Check size={8} />
                        </div>
                      </>
                    ) : (
                      <span className="text-[10px] font-mono text-slate-600">#{idx + 1}</span>
                    )}
                  </div>
                )
              })}
            </div>

            {/* Capture Button */}
            <button
              type="button"
              onClick={captureFrame}
              disabled={snapshots.length >= 5}
              className={`w-full py-2.5 rounded-xl font-medium text-xs flex items-center justify-center gap-2 transition-all ${
                snapshots.length >= 5
                  ? 'bg-bg-card border border-bg-border text-slate-500 cursor-not-allowed'
                  : 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-lg shadow-emerald-950/40'
              }`}
            >
              <Camera size={14} />
              {snapshots.length < 5
                ? `Capture Snapshot (${snapshots.length + 1}/5)`
                : 'Maximum 5 Angles Captured'}
            </button>

            <div className="text-[10px] text-slate-500 leading-relaxed bg-bg-card/60 p-2.5 rounded-lg border border-bg-border/60">
              💡 <strong>Tip:</strong> Slightly tilt and rotate your head for each snapshot to ensure accurate recognition even when looking away or reading.
            </div>
          </div>
        </div>

        {/* Form Fields */}
        <form onSubmit={handleSubmit} className="flex flex-col gap-4 pt-2 border-t border-bg-border">
          {/* Role selector */}
          <div className="flex flex-col gap-1.5">
            <label className="text-xs font-medium text-slate-300">Role</label>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setRole('student')}
                className={`py-2 px-3 rounded-lg text-xs font-semibold flex items-center justify-center gap-2 border transition-all ${
                  role === 'student'
                    ? 'bg-state-confirmed/15 border-state-confirmed text-state-confirmed'
                    : 'bg-bg-card border-bg-border text-slate-400 hover:text-white'
                }`}
              >
                <GraduationCap size={15} /> Student
              </button>
              <button
                type="button"
                onClick={() => setRole('staff')}
                className={`py-2 px-3 rounded-lg text-xs font-semibold flex items-center justify-center gap-2 border transition-all ${
                  role === 'staff'
                    ? 'bg-cyan-500/15 border-cyan-500 text-cyan-400'
                    : 'bg-bg-card border-bg-border text-slate-400 hover:text-white'
                }`}
              >
                <Briefcase size={15} /> Staff / Faculty
              </button>
            </div>
          </div>

          {/* Name & ID row */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-slate-300">
                Full Name <span className="text-state-unknown">*</span>
              </label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Dr. Rajesh Kumar or Karthikeyan"
                className="input px-3 py-2 text-xs bg-bg-card border border-bg-border rounded-lg text-white placeholder-slate-600 focus:outline-none focus:border-cyan-500"
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-slate-300">
                {role === 'staff' ? 'Employee ID' : 'Roll / Reg No'}
              </label>
              <input
                type="text"
                value={rollOrId}
                onChange={(e) => setRollOrId(e.target.value)}
                placeholder={role === 'staff' ? 'e.g. EMP-1048' : 'e.g. 21CS042'}
                className="input px-3 py-2 text-xs bg-bg-card border border-bg-border rounded-lg text-white placeholder-slate-600 focus:outline-none focus:border-cyan-500"
              />
            </div>
          </div>

          {/* Department & Position */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-slate-300">Department</label>
              <input
                type="text"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                placeholder="e.g. Computer Science & Eng"
                className="input px-3 py-2 text-xs bg-bg-card border border-bg-border rounded-lg text-white placeholder-slate-600 focus:outline-none focus:border-cyan-500"
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-slate-300">
                {role === 'staff' ? 'Designation / Title' : 'Batch / Year'}
              </label>
              <input
                type="text"
                value={position}
                onChange={(e) => setPosition(e.target.value)}
                placeholder={role === 'staff' ? 'e.g. Associate Professor & HOD' : 'e.g. 4th Year B.Tech'}
                className="input px-3 py-2 text-xs bg-bg-card border border-bg-border rounded-lg text-white placeholder-slate-600 focus:outline-none focus:border-cyan-500"
              />
            </div>
          </div>

          {/* Form Actions */}
          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-xs rounded-lg border border-bg-border text-slate-400 hover:text-white hover:bg-bg-card transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting || snapshots.length < 3 || !name.trim()}
              className={`px-5 py-2 text-xs font-semibold rounded-lg text-white transition-all ${
                isSubmitting || snapshots.length < 3 || !name.trim()
                  ? 'bg-bg-card border border-bg-border text-slate-500 cursor-not-allowed'
                  : 'bg-emerald-600 hover:bg-emerald-500 shadow-md shadow-emerald-950/40'
              }`}
            >
              {isSubmitting ? 'Enrolling Biometrics...' : 'Register & Enroll'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// Main Students & Staff Page
// ─────────────────────────────────────────────────────────────────────────────

export default function StudentsPage() {
  const qc = useQueryClient()
  const [filterRole, setFilterRole] = useState<'all' | 'student' | 'staff'>('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [isModalOpen, setIsModalOpen] = useState(false)

  const { data, isLoading, error } = useQuery({
    queryKey: ['students'],
    queryFn: () => api.students.list() as Promise<{ students: StudentInfo[]; total: number }>,
    refetchInterval: 10_000,
  })

  const handleDelete = async (name: string) => {
    try {
      await api.students.delete(name)
      qc.invalidateQueries({ queryKey: ['students'] })
    } catch (e) {
      console.error('Delete failed:', e)
    }
  }

  const allPersons = data?.students || []
  const studentCount = allPersons.filter((p) => p.role !== 'staff').length
  const staffCount = allPersons.filter((p) => p.role === 'staff').length

  const filteredPersons = allPersons.filter((person) => {
    const pRole = person.role || 'student'
    if (filterRole === 'student' && pRole !== 'student') return false
    if (filterRole === 'staff' && pRole !== 'staff') return false

    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase()
      const matchesName = person.name.toLowerCase().includes(q)
      const matchesDept = (person.department || '').toLowerCase().includes(q)
      const matchesPos = (person.position || '').toLowerCase().includes(q)
      const matchesId = (person.roll_or_id || '').toLowerCase().includes(q)
      return matchesName || matchesDept || matchesPos || matchesId
    }

    return true
  })

  return (
    <div className="h-full p-6 overflow-y-auto flex flex-col gap-6">
      {/* Top Bar Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-state-confirmed/10 border border-state-confirmed/20 flex items-center justify-center text-state-confirmed">
            <Users size={22} />
          </div>
          <div>
            <h1 className="text-xl font-bold text-white tracking-tight">Roster & Biometrics</h1>
            <p className="text-xs text-slate-400">
              Manage registered students and faculty staff profiles
            </p>
          </div>
        </div>

        {/* Enroll Button */}
        <button
          onClick={() => setIsModalOpen(true)}
          className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-medium text-xs transition-all shadow-lg shadow-emerald-950/40 self-start sm:self-auto"
        >
          <Plus size={16} />
          <span>Enroll Person</span>
        </button>
      </div>

      {/* Filter and Search Bar */}
      <div className="card p-3 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 border border-bg-border bg-bg-card/50">
        {/* Role Tabs */}
        <div className="flex items-center gap-1 p-1 rounded-lg bg-bg-surface border border-bg-border">
          <button
            onClick={() => setFilterRole('all')}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-all ${
              filterRole === 'all'
                ? 'bg-slate-800 text-white shadow'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            All ({allPersons.length})
          </button>
          <button
            onClick={() => setFilterRole('student')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-all ${
              filterRole === 'student'
                ? 'bg-state-confirmed/20 text-emerald-300 shadow border border-state-confirmed/30'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            <GraduationCap size={13} />
            Students ({studentCount})
          </button>
          <button
            onClick={() => setFilterRole('staff')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-all ${
              filterRole === 'staff'
                ? 'bg-cyan-500/20 text-cyan-300 shadow border border-cyan-500/30'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            <Briefcase size={13} />
            Staff ({staffCount})
          </button>
        </div>

        {/* Search Input */}
        <div className="relative min-w-[240px]">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by name, dept, title..."
            className="w-full pl-9 pr-3 py-1.5 text-xs bg-bg-surface border border-bg-border rounded-lg text-white placeholder-slate-600 focus:outline-none focus:border-cyan-500"
          />
        </div>
      </div>

      {/* Grid Content */}
      {isLoading && (
        <div className="flex items-center justify-center h-48 text-slate-500 text-sm">
          Loading roster data...
        </div>
      )}

      {error && (
        <div className="card p-4 border border-state-unknown/30 bg-state-unknown/10 text-state-unknown text-xs">
          Could not connect to roster database. Ensure backend is running.
        </div>
      )}

      {!isLoading && filteredPersons.length === 0 && (
        <div className="card p-8 flex flex-col items-center justify-center text-center gap-3 border-dashed border-slate-800">
          <Users size={32} className="text-slate-600" />
          <div className="text-slate-400 text-sm font-medium">No persons found</div>
          <p className="text-xs text-slate-600 max-w-sm">
            {searchQuery
              ? 'No registered persons match your search query.'
              : 'No biometric enrollments found. Click "Enroll Person" above to capture facial biometrics directly from your webcam.'}
          </p>
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4">
        <AnimatePresence>
          {filteredPersons.map((person) => (
            <PersonCard
              key={person.name}
              person={person}
              onDelete={() => handleDelete(person.name)}
            />
          ))}
        </AnimatePresence>
      </div>

      {/* Enrollment Modal */}
      <EnrollModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onEnrolled={() => qc.invalidateQueries({ queryKey: ['students'] })}
      />
    </div>
  )
}
