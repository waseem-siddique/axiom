# UI references and the rules taken from them

Waseem asked for a UI that is simple but good, "like a human-built site", and sent
three repositories to keep as design references:

- https://github.com/nexu-io/open-design
- https://github.com/nutlope/hallmark
- https://github.com/nextlevelbuilder/ui-ux-pro-max-skill

They are references, not dependencies: nothing here imports them, and the app ships
with no extra frontend packages. What follows is what was taken from each.

## Hallmark (nutlope/hallmark)

Hallmark is a design skill that exists to stop generated pages looking generated. Its
"floor" rules are the most concrete of the three, and the interface follows them:

| Rule | Where it shows up |
| --- | --- |
| Every colour and font comes from a token | `frontend/src/index.css` `:root`, mirrored into `tailwind.config.js` |
| No purple-to-blue gradient, no card inside a card, no emoji as an icon | the palette is paper, ink and one deep green; icons are inline SVG (`components/Icon.jsx`) |
| Never an eyebrow, never tracked capitals | labels are sentence case at one size smaller |
| `overflow-x: clip` on html and body | `index.css` |
| Grid tracks use `minmax(0, 1fr)` | every two-column layout in `AppShell`, `FacultyStudents`, `StudentDashboard` |
| Every interactive element has a visible `:focus-visible` state | `index.css` |
| Every animation has a `prefers-reduced-motion` fallback | `index.css` |
| The container is capped and centred; gutters grow instead | `max-w-page` with `px-[clamp(...)]` |
| No invented metric or quote | every number on screen comes from the database |

## ui-ux-pro-max-skill (nextlevelbuilder)

A searchable bank of interface rules and styles. Two of its habits were kept: pick one
style and hold it (here, "editorial paper" with a serif display face and a monospace
for numbers), and size type in a scale rather than ad hoc values. `clamp()` is used for
body size and page padding so the same layout works from a folded phone to a desktop.

## open-design (nexu-io)

A design-agent workspace built around a design system shared between screens. The part
that carried over is the idea of a small set of named primitives (`.card`, `.btn`,
`.chip`, `.rail-link`, `.num`) that every page composes, instead of one-off classes.

## Responsive behaviour asked for

- No fixed widths or heights: layout uses `clamp()`, `minmax()`, `auto-fit` grids, `dvh`.
- Screen size and orientation changes: `useViewport()` listens to `resize`,
  `orientationchange` and `visualViewport`, so the shell reacts without a reload.
- Fold and unfold: below 768px the rail becomes a sheet; between 768 and 1280 the rail
  collapses to icons; the width of the rail is a `clamp()`, not a fixed pixel value.
- State is preserved across those changes: filters, the selected student, the chosen
  semester, the import column mapping and the rail state live in `localStorage` through
  `usePersistentState`, and scroll position is kept per route in `sessionStorage`.
  Opening a student in the sheet and then widening the window moves the same detail into
  the side column instead of resetting the selection.
