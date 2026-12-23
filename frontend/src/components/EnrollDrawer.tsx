/**
 * Slide-Over Biometric Enrollment Drawer
 * Edge-native in-browser capture of 5 facial angles for Students & Faculty.
 * Submits to POST /api/students/enroll and hot-reloads running matcher in RAM.
 */
import { useState, useRef, useEffect, useCallback } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { motion, AnimatePresence } from 'framer-motion'
import {
  X,
  Camera,
  RotateCcw,
  Check,
  AlertCircle,
  GraduationCap,
  Briefcase,
  UserPlus,
} from 'lucide-react'
import { useStore } from '../store'
import { api } from '../lib/api'
import type { EnrollPersonPayload } from '../types'

const ANGLE_STEPS = [
  { label: 'Frontal', hint: 'Look directly at camera' },
  { label: 'Left 20°', hint: 'Turn head slightly left' },
  { label: 'Right 20°', hint: 'Turn head slightly right' },
  { label: 'Tilt Up 15°', hint: 'Tilt chin slightly upward' },
  { label: 'Tilt Down 15°', hint: 'Tilt head slightly down' },
]

export default function EnrollDrawer() {
  const qc = useQueryClient()
  const isOpen = useStore((s) => s.enrollDrawerOpen)
  const setOpen = useStore((s) => s.setEnrollDrawerOpen)

  const [role, setRole] = useState<'student' | 'staff'>('student')
  const [name, setName] = useState('')
  const [department, setDepartment] = useState('')
  const [position, setPosition] = useState('')
  const [rollOrId, setRollOrId] = useState('')
  const [snapshots, setSnapshots] = useState<string[]>([])
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [successToast, setSuccessToast] = useState(false)

  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const streamRef = useRef<MediaStream | null>(null)

  // Start webcam when drawer opens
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
        setErrorMessage('Camera access denied. Please grant webcam permissions.')
      })

    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop())
        streamRef.current = null
      }
    }
  }, [isOpen])

  // Capture current video frame to hidden canvas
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

  const resetSnapshots = () => {
    setSnapshots([])
    setErrorMessage(null)
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) {
      setErrorMessage('Full name is required.')
      return
    }
    if (snapshots.length < 3) {
      setErrorMessage('Capture at least 3 facial angles (recommended: all 5).')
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
      qc.invalidateQueries({ queryKey: ['students'] })
      setSuccessToast(true)
      setTimeout(() => {
        setSuccessToast(false)
        setOpen(false)
        // Reset form
        setName('')
        setDepartment('')
        setPosition('')
        setRollOrId('')
        setSnapshots([])
      }, 1200)
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Biometric enrollment failed.'
      setErrorMessage(msg)
    } finally {
      setIsSubmitting(false)
    }
  }

  const curIdx = Math.min(snapshots.length, ANGLE_STEPS.length - 1)
  const curStep = ANGLE_STEPS[curIdx]

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-0 z-50 flex justify-end">
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setOpen(false)}
            className="fixed inset-0 bg-black/60 backdrop-blur-xs"
          />

          {/* Drawer content */}
          <motion.div
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', damping: 28, stiffness: 320 }}
            className="relative z-10 w-full max-w-md bg-bg-surface border-l border-bg-border h-full flex flex-col shadow-2xl overflow-y-auto"
          >
            {/* Header */}
            <div className="flex items-center justify-between p-4 border-b border-bg-border shrink-0">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
                  <UserPlus size={16} />
                </div>
                <div>
                  <h2 className="text-sm font-bold text-white tracking-tight">Biometric Enrollment</h2>
                  <p className="text-[11px] text-slate-400">5-angle face capture for student or faculty</p>
                </div>
              </div>
              <button
                onClick={() => setOpen(false)}
                className="p-1 rounded-md text-slate-400 hover:text-white hover:bg-bg-card transition-colors"
              >
                <X size={16} />
              </button>
            </div>

            {/* Success toast notification */}
            {successToast && (
              <div className="m-4 p-3 rounded-lg bg-emerald-500/20 border border-emerald-500/40 text-emerald-300 text-xs flex items-center gap-2">
                <Check size={14} className="shrink-0" />
                <span>Enrolled successfully! Hot-reloaded into active AI pipeline.</span>
              </div>
            )}

            {errorMessage && (
              <div className="m-4 p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-400 text-xs flex items-center gap-2">
                <AlertCircle size={14} className="shrink-0" />
                <span>{errorMessage}</span>
              </div>
            )}

            {/* Video Preview & Angle Guidance */}
            <div className="p-4 space-y-3">
              <div className="relative rounded-xl overflow-hidden bg-black aspect-[4/3] border border-bg-border flex items-center justify-center">
                <video
                  ref={videoRef}
                  autoPlay
                  playsInline
                  muted
                  className="w-full h-full object-cover -scale-x-100"
                />
                <canvas ref={canvasRef} className="hidden" />

                {/* Tactical HUD Angle Banner */}
                <div className="absolute inset-x-0 bottom-0 p-2.5 bg-gradient-to-t from-black/90 via-black/60 to-transparent flex flex-col items-center">
                  <span className="text-xs font-semibold text-white">
                    {snapshots.length < 5
                      ? `Angle ${snapshots.length + 1}/5: ${curStep.label}`
                      : 'All 5 Angles Acquired'}
                  </span>
                  <span className="text-[10px] text-slate-300 font-mono">
                    {snapshots.length < 5 ? curStep.hint : 'Ready to register'}
                  </span>
                </div>
              </div>

              {/* 5-slot snapshot gallery */}
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span className="font-mono text-[11px]">
                  Acquired: <strong className="text-white">{snapshots.length} / 5</strong>
                </span>
                {snapshots.length > 0 && (
                  <button
                    type="button"
                    onClick={resetSnapshots}
                    className="flex items-center gap-1 text-[11px] text-slate-400 hover:text-red-400 transition-colors"
                  >
                    <RotateCcw size={11} /> Retake
                  </button>
                )}
              </div>

              <div className="grid grid-cols-5 gap-1.5">
                {[0, 1, 2, 3, 4].map((idx) => {
                  const img = snapshots[idx]
                  return (
                    <div
                      key={idx}
                      className={`aspect-square rounded-lg border flex flex-col items-center justify-center relative overflow-hidden ${
                        img ? 'border-emerald-500/50 bg-black' : 'border-bg-border bg-bg-card/40'
                      }`}
                    >
                      {img ? (
                        <>
                          <img
                            src={img}
                            alt={`Angle ${idx + 1}`}
                            className="w-full h-full object-cover -scale-x-100"
                          />
                          <div className="absolute top-0.5 right-0.5 bg-emerald-500 rounded-full p-0.5 text-black">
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

              {/* Capture Trigger Button */}
              <button
                type="button"
                onClick={captureFrame}
                disabled={snapshots.length >= 5}
                className={`w-full py-2.5 rounded-lg text-xs font-semibold flex items-center justify-center gap-2 transition-all ${
                  snapshots.length >= 5
                    ? 'bg-bg-card border border-bg-border text-slate-500 cursor-not-allowed'
                    : 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-sm'
                }`}
              >
                <Camera size={14} />
                {snapshots.length < 5
                  ? `Capture ${curStep.label} (${snapshots.length + 1}/5)`
                  : '5 Angles Completed'}
              </button>
            </div>

            {/* Form Fields */}
            <form onSubmit={handleSubmit} className="p-4 border-t border-bg-border space-y-3.5 mt-auto">
              {/* Role Toggle */}
              <div className="space-y-1">
                <label className="text-[11px] font-medium text-slate-400">Classroom Role</label>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setRole('student')}
                    className={`py-1.5 px-3 rounded-md text-xs font-semibold flex items-center justify-center gap-2 border transition-all ${
                      role === 'student'
                        ? 'bg-emerald-500/15 border-emerald-500/50 text-emerald-300'
                        : 'bg-bg-card border-bg-border text-slate-400 hover:text-white'
                    }`}
                  >
                    <GraduationCap size={14} /> Student
                  </button>
                  <button
                    type="button"
                    onClick={() => setRole('staff')}
                    className={`py-1.5 px-3 rounded-md text-xs font-semibold flex items-center justify-center gap-2 border transition-all ${
                      role === 'staff'
                        ? 'bg-cyan-500/15 border-cyan-500/50 text-cyan-300'
                        : 'bg-bg-card border-bg-border text-slate-400 hover:text-white'
                    }`}
                  >
                    <Briefcase size={14} /> Faculty / Staff
                  </button>
                </div>
              </div>

              {/* Name */}
              <div className="space-y-1">
                <label className="text-[11px] font-medium text-slate-400">
                  Full Name <span className="text-red-400">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={role === 'staff' ? 'e.g. Dr. Rajesh Kumar' : 'e.g. Karthikeyan S'}
                  className="w-full px-3 py-1.5 text-xs bg-bg-card border border-bg-border rounded-md text-white placeholder-slate-600 focus:outline-none focus:border-cyan-500 font-sans"
                />
              </div>

              {/* Department & Position */}
              <div className="grid grid-cols-2 gap-2">
                <div className="space-y-1">
                  <label className="text-[11px] font-medium text-slate-400">Department</label>
                  <input
                    type="text"
                    value={department}
                    onChange={(e) => setDepartment(e.target.value)}
                    placeholder="e.g. CSE"
                    className="w-full px-2.5 py-1.5 text-xs bg-bg-card border border-bg-border rounded-md text-white placeholder-slate-600 focus:outline-none focus:border-cyan-500 font-sans"
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-[11px] font-medium text-slate-400">
                    {role === 'staff' ? 'Title / Position' : 'Batch / Year'}
                  </label>
                  <input
                    type="text"
                    value={position}
                    onChange={(e) => setPosition(e.target.value)}
                    placeholder={role === 'staff' ? 'e.g. Assoc. Prof' : 'e.g. 4th Year'}
                    className="w-full px-2.5 py-1.5 text-xs bg-bg-card border border-bg-border rounded-md text-white placeholder-slate-600 focus:outline-none focus:border-cyan-500 font-sans"
                  />
                </div>
              </div>

              {/* ID / Roll No */}
              <div className="space-y-1">
                <label className="text-[11px] font-medium text-slate-400">
                  {role === 'staff' ? 'Employee ID' : 'Roll / Reg No'}
                </label>
                <input
                  type="text"
                  value={rollOrId}
                  onChange={(e) => setRollOrId(e.target.value)}
                  placeholder={role === 'staff' ? 'e.g. FAC-1042' : 'e.g. 21CS042'}
                  className="w-full px-3 py-1.5 text-xs bg-bg-card border border-bg-border rounded-md text-white placeholder-slate-600 focus:outline-none focus:border-cyan-500 font-sans"
                />
              </div>

              {/* Submit Button */}
              <button
                type="submit"
                disabled={isSubmitting || snapshots.length < 3 || !name.trim()}
                className={`w-full py-2.5 rounded-lg text-xs font-semibold text-white transition-all ${
                  isSubmitting || snapshots.length < 3 || !name.trim()
                    ? 'bg-bg-card border border-bg-border text-slate-500 cursor-not-allowed'
                    : 'bg-emerald-600 hover:bg-emerald-500 shadow-sm'
                }`}
              >
                {isSubmitting ? 'Extracting 512-D Biometrics...' : 'Register & Hot-Reload'}
              </button>
            </form>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  )
}

