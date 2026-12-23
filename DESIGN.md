---
name: AI Attendance Studio
description: Precision edge-native computer vision classroom attendance and spatial tracking console
colors:
  bg-base: "#090b0e"
  bg-surface: "#0f1217"
  bg-panel: "#151921"
  border-subtle: "#1c222b"
  border-focus: "#2a3442"
  text-primary: "#f1f5f9"
  text-secondary: "#94a3b8"
  text-muted: "#64748b"
  faculty-cyan: "#00b4d8"
  student-emerald: "#10b981"
  grace-amber: "#f59e0b"
  alert-crimson: "#ef4444"
typography:
  interface:
    fontFamily: "Plus Jakarta Sans, system-ui, -apple-system, sans-serif"
    scaleRatio: 1.15
  telemetry:
    fontFamily: "JetBrains Mono, monospace"
    featureSettings: "'tnum' on, 'zero' on"
rounded:
  sm: "4px"
  md: "6px"
  lg: "10px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
---

# Design System

<!-- impeccable:design-schema 1 -->

## Overview
A precision, edge-native telemetry console for real-time classroom attendance tracking. The interface prioritizes high information density, instant scanability, and tactile feedback over decorative fluff. It eliminates generic "AI slop" (no nested cards, no fake gradient text, no purple glow halos) in favor of a disciplined, purposeful industrial control room aesthetic.

## Colors
- **Foundations**: Deep obsidian canvas (`#090b0e`), elevated panel surfaces (`#0f1217`), structural dividers (`#1c222b`).
- **Semantic Roles**:
  - **Faculty / Dais Station**: `#00b4d8` (Deep Tactical Cyan) — Reserved exclusively for the professor, blackboard podium, and teaching roster.
  - **Confirmed Student**: `#10b981` (Emerald Green) — Indicates positive biometric verification (>0.45 similarity).
  - **Note-Taking / Desk Anchor**: `#0284c7` (Sky Blue) — Seated student actively writing or viewing screen.
  - **Grace Period (Temporary Departure)**: `#f59e0b` (Amber) — 120-second active countdown before marking absent.
  - **Uncertain / Unknown**: `#ef4444` (Crimson) — Unverified face requiring manual confirmation.

## Typography
- **UI & Controls**: Clean, neutral, high-legibility geometric sans (`Plus Jakarta Sans` or platform sans). Fixed rem sizing, tight 1.15 scale steps.
- **Data & Telemetry**: Tabular monospace (`JetBrains Mono`) for FPS gauges, timestamps, coordinates, similarity percentages, and countdown clocks. Numbers are strictly monospaced to prevent layout jitter during 30 FPS updates.

## Layout & Spatial Principles
- **Mode: Operate**: The user is actively monitoring an ongoing lecture. Every component serves task execution.
- **Split-Screen Command Studio**:
  - **Left 65% (Vision Stage)**: Continuous 30 FPS hardware-decoded video feed with razor-thin tactical corner brackets, zero obscuration of student faces, and instantaneous mode toggles.
  - **Right 35% (Spatial Telemetry & Ledger)**:
    - **Faculty Rostrum Banner**: Pinned status indicator showing the lecturer at the blackboard.
    - **Classroom Ledger**: Dense, tabular attendee stream with sortable columns (Seat, Name, Role, Desk State, Confidence, Dwell Time).
    - **Spatial Mini-Radar**: Interactive 2D top-down vector radar displaying the blackboard wall, dais podium, and student desk matrix.
- **Refused Anti-Patterns**:
  - NO 4-box bento cards with arbitrary big numbers.
  - NO nested cards within cards.
  - NO gradient text or blurry colored dropshadows.
  - NO modals for standard workflows (enrollment and filters are integrated directly into workspace drawers and quick action triggers).

## Elevation & Depth
- Flat, tonal layering. Elevation is established through crisp 1px borders (`#1c222b`) and subtle background lightness differences (`#090b0e` -> `#0f1217` -> `#151921`), never through exaggerated multi-color box shadows.

## Components
- **Buttons**: Compact 32px height, 1px structural border, clear hover and active depression states, keyboard accessible.
- **Tactical Brackets**: 4 L-shaped corner brackets drawn directly on the canvas overlay, replacing intrusive filled rectangles.
- **Countdown Ticker**: Monospaced countdown badge with shrinking timeline bar for students in the 120s grace period.

## Do's and Don'ts
- **DO** keep faculty members physically and logically separate from student desks at all times.
- **DO** use tabular monospace for all numeric telemetry to eliminate layout reflow.
- **DON'T** use purple or pink gradients.
- **DON'T** wrap every single metric in a rounded card container.

