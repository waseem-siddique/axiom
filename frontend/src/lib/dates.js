// Calendar days, in the student's own timezone.
//
// A week is a set of dates, not instants: Monday starts where the student is, not
// where the server is. `toISOString()` converts to UTC first, which turns local
// midnight into the previous day in any timezone ahead of Greenwich, so every
// date in the interface goes through these helpers instead.
export function toIso(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function todayIso() {
  return toIso(new Date());
}

export function shiftDays(iso, days) {
  const base = iso ? new Date(`${iso}T00:00:00`) : new Date();
  base.setDate(base.getDate() + days);
  return toIso(base);
}

export function formatDay(iso) {
  if (!iso) return "";
  return new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
  });
}

export function formatLongDay(iso) {
  if (!iso) return "";
  return new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
