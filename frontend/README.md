# AttendIQ — Frontend

React 19 + TypeScript + Vite dashboard for **AttendIQ**, served statically by the FastAPI backend from `frontend/dist/` on `http://localhost:8000`.

## Stack

- **UI & Routing:** React 19, TypeScript, React Router 7, Tailwind CSS
- **State & Data:** Zustand (live WebSocket stream & theme state), TanStack Query
- **3D & Charts:** Three.js / React Three Fiber (`Seats` 3D classroom map), Recharts (`Reports`)
- **Motion & Icons:** Framer Motion, Lucide React

## Pages

| Route | Page | Purpose |
| :--- | :--- | :--- |
| `/live` | Live Feed | Full-scale 30 FPS canvas stream, vector HUD overlays, slide-out telemetry drawer |
| `/seats` | Seat Map | Interactive 3D classroom with blackboard, elevated faculty dais, and 4×4 desk matrix |
| `/attendance` | Attendance | Live searchable, sortable ledger with CSV / JSON export |
| `/students` | Roster & Faculty | Directory of students & staff with role badges and biometric enrollment |
| `/reports` | Reports | Attendance trends and session bar charts |
| `/chat` | Qwen AI | Natural-language Q&A via local Ollama SSE streaming |
| `/settings` | Settings | Runtime thresholds, overlay mode, and mode configuration |

## Development

```bash
cd frontend
pnpm install        # or npm install
pnpm run dev        # HMR dev server on http://localhost:5173
pnpm run build      # Type-check (tsc -b) + production bundle to dist/
pnpm run lint       # Run Oxlint
```

When using the root single-command launcher (`.\start_server.ps1`), `frontend/dist/` is automatically rebuilt whenever source files change.
