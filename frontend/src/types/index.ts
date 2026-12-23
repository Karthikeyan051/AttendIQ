// Global TypeScript types for AI Attendance System

export interface EntityModel {
  track_id: number
  person_name: string | null
  role?: 'student' | 'staff'
  department?: string
  position?: string
  is_confirmed: boolean
  recognition_confidence: number
  bbox: [number, number, number, number]  // [x1, y1, x2, y2] in pixel coords
  seat_id: number | null
  state: 'confirmed' | 'uncertain' | 'unknown' | 'grace'
  color_hex: string  // e.g. "#22c55e"
}

export interface StatsModel {
  fps: number
  present_count: number
  total_in_room: number
  active_desks: number
  session_active: boolean
  app_mode: 'college' | 'office'
  overlay_mode: 'brackets' | 'box' | 'silhouette'
  debug_mode: boolean
  faculty_present?: boolean
  faculty_name?: string | null
  faculty_dept?: string | null
  faculty_pos?: string | null
}

export interface StreamPayload {
  entities: EntityModel[]
  stats: StatsModel
  timestamp: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string
}

export interface StudentInfo {
  name: string
  role?: 'student' | 'staff'
  department?: string
  position?: string
  roll_or_id?: string
  angle_count: number
  enrolled_at: string
  quality_scores: number[]
}

export interface EnrollPersonPayload {
  name: string
  role: 'student' | 'staff'
  department: string
  position: string
  roll_or_id: string
  snapshots: string[]
}

export interface SeatAssignment {
  seat_id: number
  person_name: string | null
  state: string
  color_hex: string
  confidence: number
}

export interface SessionRecord {
  started_at?: string
  ended_at?: string
  persons?: Record<string, {
    status: string
    first_seen: string
    last_seen: string
    active_duration_seconds: number
  }>
}

export interface AppSettings {
  overlay_mode: 'brackets' | 'box' | 'silhouette'
  app_mode: 'college' | 'office'
  debug_mode: boolean
  similarity_threshold: number
  grace_period_seconds: number
}
