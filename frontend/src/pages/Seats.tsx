/**
 * Seating Map Page — 3D Top-Down Classroom Simulation using React Three Fiber.
 * Features:
 *   - Front Wall-Mounted 3D Blackboard with chalk header & chalk tray.
 *   - Elevated Wooden Faculty Dais & Lectern with laptop and dynamic Cyan status beacon.
 *   - Multi-row student benches facing the teaching stage (Staff never seated at student desks).
 *   - Interactive OrbitControls for 360° inspection.
 */
import { useRef, useState } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import type { ThreeEvent } from '@react-three/fiber'
import { Text, OrbitControls, Grid } from '@react-three/drei'
import * as THREE from 'three'
import { useStore } from '../store'
import type { EntityModel } from '../types'

const STATE_COLORS: Record<string, string> = {
  confirmed: '#10b981',  // Emerald
  desk:      '#00b4d8',  // Cyan/Note-Taking
  uncertain: '#f59e0b',  // Amber
  unknown:   '#ef4444',  // Red
  grace:     '#a855f7',  // Purple
  empty:     '#1e2430',  // Dark Slate
}

// ── 3D Student Desk Mesh ─────────────────────────────────────────────────────
interface DeskMeshProps {
  position: [number, number, number]
  color: string
  label: string
  onSelect: (label: string) => void
  isSelected: boolean
}

function DeskMesh({ position, color, label, onSelect, isSelected }: DeskMeshProps) {
  const meshRef = useRef<THREE.Mesh>(null!)
  const targetColor = new THREE.Color(color)
  const currentColor = useRef(new THREE.Color(color))

  useFrame((_, delta) => {
    if (meshRef.current) {
      currentColor.current.lerp(targetColor, delta * 4)
      ;(meshRef.current.material as THREE.MeshStandardMaterial).color.copy(currentColor.current)
      const targetScale = isSelected ? 1.08 : 1.0
      meshRef.current.scale.lerp(new THREE.Vector3(targetScale, targetScale, targetScale), delta * 6)
    }
  })

  return (
    <group position={position}>
      {/* Desk surface */}
      <mesh
        ref={meshRef}
        position={[0, 0.35, 0]}
        castShadow
        receiveShadow
        onClick={(e: ThreeEvent<MouseEvent>) => {
          e.stopPropagation()
          onSelect(label)
        }}
      >
        <boxGeometry args={[0.85, 0.06, 0.5]} />
        <meshStandardMaterial color={color} roughness={0.4} metalness={0.2} />

        {/* Desk ID text */}
        <Text
          position={[0, 0.05, 0]}
          fontSize={0.09}
          color="#ffffff"
          anchorX="center"
          anchorY="middle"
          maxWidth={0.8}
        >
          {label}
        </Text>

        {/* Selected ring */}
        {isSelected && (
          <mesh position={[0, -0.04, 0]} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.48, 0.54, 32]} />
            <meshBasicMaterial color={color} transparent opacity={0.6} />
          </mesh>
        )}

        {/* Dynamic colorful state underglow */}
        {color !== STATE_COLORS.empty && (
          <pointLight position={[0, 0.45, 0]} color={color} intensity={0.75} distance={1.3} />
        )}
      </mesh>

      {/* Desk legs */}
      <mesh position={[-0.38, 0.17, -0.2]} castShadow>
        <cylinderGeometry args={[0.02, 0.02, 0.35, 8]} />
        <meshStandardMaterial color="#334155" metalness={0.7} />
      </mesh>
      <mesh position={[0.38, 0.17, -0.2]} castShadow>
        <cylinderGeometry args={[0.02, 0.02, 0.35, 8]} />
        <meshStandardMaterial color="#334155" metalness={0.7} />
      </mesh>
      <mesh position={[-0.38, 0.17, 0.2]} castShadow>
        <cylinderGeometry args={[0.02, 0.02, 0.35, 8]} />
        <meshStandardMaterial color="#334155" metalness={0.7} />
      </mesh>
      <mesh position={[0.38, 0.17, 0.2]} castShadow>
        <cylinderGeometry args={[0.02, 0.02, 0.35, 8]} />
        <meshStandardMaterial color="#334155" metalness={0.7} />
      </mesh>

      {/* Chair behind desk */}
      <mesh position={[0, 0.22, 0.42]} castShadow>
        <boxGeometry args={[0.4, 0.04, 0.35]} />
        <meshStandardMaterial color="#1e293b" roughness={0.6} />
      </mesh>
      <mesh position={[0, 0.44, 0.58]} castShadow>
        <boxGeometry args={[0.38, 0.4, 0.04]} />
        <meshStandardMaterial color="#1e293b" roughness={0.6} />
      </mesh>
    </group>
  )
}

// ── 3D Blackboard Component ──────────────────────────────────────────────────
function ClassroomBlackboard() {
  return (
    <group position={[0, 1.4, -3.2]}>
      {/* Outer wooden frame */}
      <mesh position={[0, 0, -0.02]} castShadow>
        <boxGeometry args={[5.6, 1.8, 0.06]} />
        <meshStandardMaterial color="#451a03" roughness={0.7} />
      </mesh>

      {/* Dark Slate Chalkboard surface */}
      <mesh position={[0, 0, 0.01]} receiveShadow>
        <boxGeometry args={[5.4, 1.64, 0.02]} />
        <meshStandardMaterial color="#064e3b" roughness={0.9} />
      </mesh>

      {/* Chalk tray */}
      <mesh position={[0, -0.84, 0.06]} castShadow>
        <boxGeometry args={[5.0, 0.05, 0.12]} />
        <meshStandardMaterial color="#78350f" roughness={0.7} />
      </mesh>

      {/* Chalk pieces & eraser */}
      <mesh position={[-0.8, -0.8, 0.08]} castShadow>
        <boxGeometry args={[0.18, 0.04, 0.08]} />
        <meshStandardMaterial color="#fef08a" roughness={0.8} />
      </mesh>
      <mesh position={[0.6, -0.8, 0.08]} castShadow>
        <boxGeometry args={[0.22, 0.04, 0.09]} />
        <meshStandardMaterial color="#334155" roughness={0.5} />
      </mesh>

      {/* Chalk text header */}
      <Text
        position={[0, 0.55, 0.03]}
        fontSize={0.16}
        color="#a7f3d0"
        anchorX="center"
        anchorY="middle"
        letterSpacing={0.06}
      >
        LECTURE HALL · COMPUTER SCIENCE
      </Text>
      <Text
        position={[0, 0.25, 0.03]}
        fontSize={0.11}
        color="#93c5fd"
        anchorX="center"
        anchorY="middle"
      >
        AI ATTENDANCE & SPATIAL RADAR
      </Text>
    </group>
  )
}

// ── 3D Faculty Dais & Podium Component ───────────────────────────────────────
function FacultyDais({ faculty }: { faculty: EntityModel | null }) {
  const isPresent = Boolean(faculty && faculty.is_confirmed)
  const beaconRef = useRef<THREE.Mesh>(null!)

  useFrame((state) => {
    if (beaconRef.current && isPresent) {
      const t = state.clock.getElapsedTime()
      const s = 1.0 + Math.sin(t * 3) * 0.05
      beaconRef.current.scale.set(s, s, s)
    }
  })

  return (
    <group position={[0, 0, -2.2]}>
      {/* 1. Elevated Wooden Dais Platform */}
      <mesh position={[0, 0.1, 0]} receiveShadow castShadow>
        <boxGeometry args={[4.2, 0.2, 1.6]} />
        <meshStandardMaterial color="#3b1d11" roughness={0.6} metalness={0.1} />
      </mesh>

      {/* Podium / Lectern */}
      <group position={[0, 0.2, 0.2]}>
        {/* Angled wooden stand */}
        <mesh position={[0, 0.5, 0]} castShadow>
          <boxGeometry args={[0.65, 0.9, 0.45]} />
          <meshStandardMaterial color="#582a17" roughness={0.5} />
        </mesh>

        {/* Laptop on podium */}
        <mesh position={[0, 0.96, -0.02]} castShadow>
          <boxGeometry args={[0.32, 0.02, 0.22]} />
          <meshStandardMaterial color="#0f172a" metalness={0.8} />
        </mesh>
        <mesh position={[0, 1.06, -0.1]} rotation={[-0.3, 0, 0]}>
          <boxGeometry args={[0.32, 0.2, 0.015]} />
          <meshStandardMaterial
            color={isPresent ? '#00b4d8' : '#334155'}
            emissive={isPresent ? '#00b4d8' : '#000000'}
            emissiveIntensity={isPresent ? 0.4 : 0}
          />
        </mesh>

        {/* Microphone */}
        <mesh position={[0.22, 1.05, 0.05]} rotation={[-0.4, 0.2, 0]}>
          <cylinderGeometry args={[0.008, 0.008, 0.25, 8]} />
          <meshStandardMaterial color="#94a3b8" metalness={0.9} />
        </mesh>
      </group>

      {/* Teacher's Executive Chair */}
      <mesh position={[0, 0.45, -0.45]} castShadow>
        <boxGeometry args={[0.48, 0.06, 0.45]} />
        <meshStandardMaterial color="#1e1e24" roughness={0.7} />
      </mesh>
      <mesh position={[0, 0.8, -0.65]} castShadow>
        <boxGeometry args={[0.46, 0.65, 0.06]} />
        <meshStandardMaterial color="#1e1e24" roughness={0.7} />
      </mesh>

      {/* Dynamic Cyan Beacon / Hologram on Dais */}
      {isPresent ? (
        <group position={[0, 0.21, 0]}>
          <mesh ref={beaconRef} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.9, 1.05, 32]} />
            <meshBasicMaterial color="#00b4d8" transparent opacity={0.75} />
          </mesh>
          <pointLight color="#00b4d8" intensity={1.8} distance={3.5} position={[0, 1.0, 0]} />

          {/* Floating Teacher Badge */}
          <Text
            position={[0, 1.45, 0.2]}
            fontSize={0.13}
            color="#38bdf8"
            anchorX="center"
            anchorY="middle"
          >
            {`[FACULTY] ${faculty?.person_name || 'Instructor'}`}
          </Text>
          <Text
            position={[0, 1.3, 0.2]}
            fontSize={0.09}
            color="#bae6fd"
            anchorX="center"
            anchorY="middle"
          >
            {faculty?.department ? `${faculty.department} · On Dais` : 'Active at Blackboard'}
          </Text>
        </group>
      ) : (
        <group position={[0, 0.21, 0]}>
          <Text
            position={[0, 1.25, 0.2]}
            fontSize={0.1}
            color="#64748b"
            anchorX="center"
            anchorY="middle"
          >
            [Faculty Dais — Vacant]
          </Text>
        </group>
      )}
    </group>
  )
}

// ── Complete Classroom Scene ─────────────────────────────────────────────────
function ClassroomScene({
  studentDesks,
  faculty,
  theme,
}: {
  studentDesks: { id: number | string; label: string; color: string }[]
  faculty: EntityModel | null
  theme: 'vibrant' | 'dark' | 'daylight'
}) {
  const [selected, setSelected] = useState<string | null>(null)

  const isVibrant = theme === 'vibrant'
  const isDaylight = theme === 'daylight'

  return (
    <>
      {/* Dynamic Lighting adapted to active theme */}
      <ambientLight intensity={isDaylight ? 1.15 : isVibrant ? 0.75 : 0.45} />
      <directionalLight
        position={[6, 10, 6]}
        intensity={isDaylight ? 1.4 : isVibrant ? 1.25 : 0.9}
        castShadow
      />

      {/* Blackboard & Dais Warm Spotlight */}
      <spotLight
        position={[0, 6.2, -1.0]}
        intensity={isVibrant ? 2.8 : isDaylight ? 1.5 : 1.8}
        angle={0.7}
        penumbra={0.6}
        color={isVibrant ? '#e0f2fe' : isDaylight ? '#ffffff' : '#38bdf8'}
        castShadow
      />

      {/* Colorful stage & classroom rim lights */}
      {isVibrant && (
        <>
          <pointLight position={[-6, 4, -1]} intensity={1.4} color="#00b4d8" />
          <pointLight position={[6, 4, 1]} intensity={1.2} color="#f59e0b" />
          <pointLight position={[0, 2.5, -3.2]} intensity={0.9} color="#10b981" />
        </>
      )}

      {/* Floor Grid adapted to theme */}
      <Grid
        args={[14, 12]}
        position={[0, 0, 0]}
        cellSize={0.5}
        cellThickness={0.4}
        cellColor={isDaylight ? '#cbd5e1' : isVibrant ? '#1e3a5f' : '#1c222b'}
        sectionSize={1.2}
        sectionThickness={0.7}
        sectionColor={isDaylight ? '#94a3b8' : isVibrant ? '#2563eb' : '#262f3d'}
        fadeDistance={24}
        infiniteGrid={false}
      />

      {/* 1. Wall Blackboard */}
      <ClassroomBlackboard />

      {/* 2. Elevated Faculty Dais */}
      <FacultyDais faculty={faculty} />

      {/* 3. Student Desk Matrix (Rows facing Dais) */}
      {studentDesks.map((d, i) => {
        const cols = 4
        const colIdx = i % cols
        const rowIdx = Math.floor(i / cols)
        const spacingX = 1.3
        const spacingZ = 1.0
        const posX = (colIdx - (cols - 1) / 2) * spacingX
        const posZ = -0.6 + rowIdx * spacingZ

        return (
          <DeskMesh
            key={d.id}
            position={[posX, 0, posZ]}
            color={d.color}
            label={d.label}
            onSelect={setSelected}
            isSelected={selected === d.label}
          />
        )
      })}

      <OrbitControls
        enablePan={true}
        maxPolarAngle={Math.PI / 2.1}
        minDistance={3.5}
        maxDistance={15}
      />
    </>
  )
}

// ── Main Seats Page ──────────────────────────────────────────────────────────
export default function SeatsPage() {
  const entities = useStore((s) => s.entities)
  const theme = useStore((s) => s.theme)

  // Strictly separate staff from students
  const faculty = entities.find((e) => e.role === 'staff' && e.is_confirmed) || null
  const students = entities.filter((e) => e.role !== 'staff')

  // Map student entities to benches
  const studentDesks = students.map((st) => ({
    id: st.seat_id ?? st.track_id,
    label: st.person_name ? `[S${st.seat_id || 1}] ${st.person_name}` : `Desk #${st.seat_id || 1}`,
    color: st.color_hex || STATE_COLORS[st.state] || STATE_COLORS.empty,
  }))

  // Pad to 16 student desks (4x4 matrix)
  const totalSlots = Math.max(studentDesks.length, 16)
  for (let i = studentDesks.length; i < totalSlots; i++) {
    studentDesks.push({
      id: i + 1,
      label: `Desk ${i + 1}`,
      color: STATE_COLORS.empty,
    })
  }

  return (
    <div className="h-full w-full flex flex-col bg-bg-base">
      {/* Top Legend Bar */}
      <div className="flex items-center gap-6 px-6 py-3 bg-bg-surface border-b border-bg-border shrink-0">
        <span className="text-xs text-slate-400 font-mono font-semibold uppercase tracking-wider">
          Classroom Status
        </span>

        {/* Faculty Badge */}
        <div className="flex items-center gap-2 px-2.5 py-1 rounded border border-cyan-500/40 bg-cyan-500/10">
          <div className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse" />
          <span className="text-xs font-mono text-cyan-300">
            {faculty ? `Faculty: ${faculty.person_name}` : 'Faculty Dais: Vacant'}
          </span>
        </div>

        {/* State chips */}
        <div className="hidden sm:flex items-center gap-4">
          <div className="flex items-center gap-1.5 text-xs text-slate-400">
            <div className="w-2.5 h-2.5 rounded-sm bg-emerald-500" />
            <span>Present</span>
          </div>
          <div className="flex items-center gap-1.5 text-xs text-slate-400">
            <div className="w-2.5 h-2.5 rounded-sm bg-cyan-500" />
            <span>Note-Taking</span>
          </div>
          <div className="flex items-center gap-1.5 text-xs text-slate-400">
            <div className="w-2.5 h-2.5 rounded-sm bg-amber-500" />
            <span>Away (Grace)</span>
          </div>
          <div className="flex items-center gap-1.5 text-xs text-slate-400">
            <div className="w-2.5 h-2.5 rounded-sm bg-slate-700" />
            <span>Empty</span>
          </div>
        </div>

        <div className="flex-1" />
        <span className="text-xs font-mono text-slate-500">
          {students.filter((s) => s.is_confirmed).length} / {studentDesks.length} desks occupied · Orbit with mouse
        </span>
      </div>

      {/* 3D Canvas */}
      <div className="flex-1 relative">
        <Canvas
          camera={{ position: [0, 6.5, 7.5], fov: 48 }}
          shadows
          gl={{ antialias: true }}
          style={{
            background:
              theme === 'daylight' ? '#f1f5f9' : theme === 'vibrant' ? '#0c1322' : '#090b0e',
          }}
        >
          <ClassroomScene studentDesks={studentDesks} faculty={faculty} theme={theme} />
        </Canvas>
      </div>
    </div>
  )
}
