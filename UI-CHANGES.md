# AXIOM — UI Changes & Behaviour (Visual Polish Update)

Date: 2026-12-27

This document describes the visual/animation improvements added to the AXIOM frontend, how each new
behaviour works, and which files were touched. No backend logic, data model, or academic
calculations were changed — this is a pure front-end presentation layer update.

## 1. Ask AXIOM — round bloom open/close morph

**File:** `frontend/src/components/FloatingAskAxiom.jsx`

**Before:** the floating panel expanded from a zero-sized hidden box, which read as a fade-in
rather than a shape change.

**After:** the panel now literally **blooms out of a circle** when opened and **collapses back
into a circle** when closed:

- Collapsed state is a visible 56px `rounded-full` disc anchored over the pill button
  (`h-14 w-14 scale-75 translate-y-2`).
- Expanded state is the normal responsive panel (chat or processing view).
- The morph is driven by CSS transitions on `.axiom-float-panel` with a springy
  `cubic-bezier(0.34, 1.42, 0.64, 1)` — the slight overshoot makes the circle "pop" on open —
  plus a 400ms width/height/border-radius transition for smooth shape change.
- `will-change` hints keep the animation on the GPU.
- The pill button gained an accent-tinted soft glow so it reads as the "hero" control.

**Behaviour:** open = circle expands into the teardrop panel with a small elastic overshoot;
close = panel shrinks and rounds back into a 56px circle before fading. Works for both the
chat view and the AI processing report view. Fully disabled under
`prefers-reduced-motion`.

## 2. SaaS-grade backgrounds

**Files:** `frontend/src/index.css`, `frontend/src/pages/Landing.jsx`,
`frontend/src/components/AppShell.jsx`

- **Aurora mesh hero wash** — `.ambient-wash` upgraded from a single radial glow to a layered
  mesh: two soft accent blooms + a faint ochre counterpoint + a subtle `::after` halo. Used on
  the landing hero and login pages. Stays very light (6–12% opacity mixes).
- **Technical grid** — new `.bg-grid-subtle` utility: a faint 48px line grid (line colour at
  ~15% mix) applied to the landing page and the whole app shell. Gives dashboards a subtle
  "precision SaaS" texture without clutter.
- **Breathing hero orb** — new `.ambient-orb`: a slowly drifting (18s alternate) blurred accent
  glow behind the landing hero. Hidden when reduced motion is preferred.

## 3. Motion kit (new shared components)

**File:** `frontend/src/components/Motion.jsx` *(new)*

- **`Reveal`** — rise-and-fade entrance. Supports a stagger `delay` and an `inView` variant
  that triggers once when scrolled into view (`whileInView`, `once: true`).
- **`CountUp`** — animates a number up from zero on mount using `motion/react`
  (`useMotionValue` + `useTransform` + `animate`). Uses the app's `.num` tabular-numeral class
  so the digit width never jiggles the layout while counting.
- Both respect `prefers-reduced-motion` because the global CSS zeroes animation/transition
  durations for that preference.

## 4. Dashboard count-ups and staggered entries

**Files:** `frontend/src/pages/StudentDashboard.jsx`,
`frontend/src/pages/FacultyStudents.jsx`

- **Student dashboard** — all 5 stat tiles (Average, Target, Attendance, Below pass, Tasks
  open) now count up with a staggered cascade (0.02s → 0.18s offsets). The subjects list and
  the plan/today sections reveal when scrolled into view.
- **Faculty dashboard** — the 4 overview stat tiles count up the same way. The student roster
  rows cascade in left-to-right with a **capped stagger**:
  `delay = Math.min(index * 0.022, 0.35)` — so a 64-student roster finishes its cascade in
  under 0.4s instead of waiting row-by-row.
- All displayed values are the **real numbers from the API** — CountUp only animates the
  display of values the backend already returned. No fabricated data.

## 5. Route crossfade

**File:** `frontend/src/components/AppShell.jsx`

Dashboard/tab navigation was upgraded from a fade-in to a proper `AnimatePresence`
crossfade (`mode="popLayout"`): the incoming page slides up into place while the outgoing
page slides up and out. Every route change inside the app shell now feels like a smooth page
turn instead of a hard swap.

## 6. Landing page reveal animations

**File:** `frontend/src/pages/Landing.jsx`

- "How it works" steps, the modules list, and the team grid now have staggered `whileInView`
  rise/slide reveals (one-shot, 0.03–0.08s stagger).
- The hero now includes the drifting `.ambient-orb` glow.

## Files changed

| File | Change |
|---|---|
| `frontend/src/components/FloatingAskAxiom.jsx` | Round bloom morph for panel open/close |
| `frontend/src/index.css` | Aurora wash, grid, orb, springy panel transition, reduced-motion guards |
| `frontend/src/components/Motion.jsx` | New `Reveal` + `CountUp` primitives |
| `frontend/src/pages/StudentDashboard.jsx` | Count-up stat tiles, in-view reveals |
| `frontend/src/pages/FacultyStudents.jsx` | Count-up stat tiles, capped-stagger roster cascade |
| `frontend/src/components/AppShell.jsx` | AnimatePresence route crossfade, grid background |
| `frontend/src/pages/Landing.jsx` | Hero orb, staggered section reveals, grid background |

## How to run

```powershell
cd axiom\backend
# install deps + run the local PostgreSQL cluster + API per scripts/dev.ps1 (port 5434)

cd axiom\frontend
npm install
npm run dev        # http://localhost:5173
```

Verify: open the landing page (aurora + grid + orb), open the Ask AXIOM pill in any
dashboard (round bloom), switch tabs in the app shell (crossfade), and open a dashboard with
marks imported to watch the stat tiles count up.

## Verification status

- `npm run build` passes (Vite, 556 modules).
- Verified in browser: round morph open/close, grid + aurora backgrounds, student dashboard
  count-up tiles, route crossfade.
- Faculty roster cascade: build-verified, same primitives as the verified student side.
- `prefers-reduced-motion` respected across all new animations.
