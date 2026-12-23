# Product

<!-- impeccable:product-schema 1 -->

## Platform
web

## Users
Classroom instructors, department heads, and academic lab assistants who need real-time, non-intrusive headcount and biometric attendance tracking during active lectures without manual roll calls.

## Product Purpose
Provide an autonomous, edge-native AI attendance and classroom spatial tracking studio running entirely on local laptop hardware (NVIDIA RTX 5050 GPU) at a continuous 30 FPS, cleanly separating teaching faculty at the front dais from students seated in audience rows.

## Positioning
An offline, privacy-first computer vision attendance system that eliminates proprietary cloud biometric subscriptions and manual roll calls by executing SCRFD face detection, ArcFace 512-D embedding extraction, and YOLO upper-body tracking locally in under 30ms.

## Operating Context
College lecture halls and lab environments. A webcam captures the room from a front or corner angle. The professor lectures at the blackboard and podium; students work at numbered rows of benches. Ambient lighting varies throughout the day.

## Capabilities and Constraints
- Real-time video processing locked to 30 FPS on local GPU using ONNX Runtime with CUDA Execution Provider.
- Strict role separation: Faculty members are anchored to the Front Dais / Podium near the Blackboard; students occupy desk seats.
- 5-angle biometric enrollment directly in the browser with live camera feedback and zero terminal usage.
- In-memory hot-reloading of ArcFace vectors without server restarts.
- Local Qwen 2.5 LLM assistant queried via Ollama for instant natural-language attendance telemetry.
- Zero external cloud dependencies; all student biometric embeddings and logs stay on the laptop disk.

## Brand Commitments
- Restrained, dark industrial aesthetic with zero generic "AI slop" (no nested cards, no fake gradient text, no purple glow halos).
- Tactical, high-contrast typography: Space Grotesk for titles, JetBrains Mono for telemetry and timers, clean neutral sans for UI controls.
- Functional semantic palette: Emerald Green (`#22c55e`) for confirmed students, Tactical Cyan (`#06b6d4`) for faculty/staff, Amber (`#f59e0b`) for grace/temporary departure, Crimson (`#ef4444`) for unknown persons.

## Evidence on Hand
- Enrolled biometric vectors in `data/enrollments/enrollments.json`.
- Historical attendance session logs in `data/attendance_sessions.json`.
- Real GPU benchmarks on RTX 5050: FaceEngine at 12ms, ONNX YOLO at 18ms, live stream at 28.4 FPS.

## Product Principles
1. **Earned Familiarity Over Novelty**: The dashboard is a precision command studio, not a landing page. Scanability, dense data tables, and rapid status assessment outrank decorative containers.
2. **Classroom Reality**: Faculty lead from the dais; students occupy benches. They must never be lumped into the same desk counter or map table.
3. **Deterministic Local Autonomy**: Everything runs on device. No network drop can interrupt attendance tracking or face enrollment.
4. **Immediate Spatial Truth**: Status indicators reflect physical reality (present, note-taking, stepped away on grace timer) with clear temporal countdowns.

