/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      screens: {
        xs: "380px",
        // Two sizes beyond the usual desktop set: a 1080p laptop docked to a TV,
        // and a 4K panel. Layouts use them to add columns, never to shrink type.
        "3xl": "1920px",
        "4xl": "2560px",
      },
      colors: {
        paper: "var(--paper)",
        surface: "var(--surface)",
        sunk: "var(--surface-sunk)",
        ink: "var(--ink)",
        soft: "var(--ink-soft)",
        faint: "var(--ink-faint)",
        line: "var(--line)",
        "line-strong": "var(--line-strong)",
        accent: "var(--accent)",
        "accent-soft": "var(--accent-soft)",
        "on-accent": "var(--on-accent)",
        ochre: "var(--ochre)",
        warn: "var(--warn)",
        "warn-soft": "var(--warn-soft)",
        danger: "var(--danger)",
        "danger-soft": "var(--danger-soft)",
        good: "var(--good)",
        "good-soft": "var(--good-soft)",
      },
      fontFamily: {
        display: ["var(--font-display)"],
        sans: ["var(--font-body)"],
        mono: ["var(--font-mono)"],
      },
      borderRadius: {
        card: "var(--radius)",
        pill: "999px",
      },
      maxWidth: {
        page: "var(--page-max)",
      },
    },
  },
  plugins: [],
};
