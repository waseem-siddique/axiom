// Shared wording for classroom bands and attention flags. The faculty
// overview, classroom Cohort tab, follow-up reports, and student dashboard
// all use these labels so the same snapshot never appears under two names.
export const BAND_LABELS = {
  CRITICAL: "Critical",
  WATCH: "Watch",
  REGULAR: "On track",
  OK: "On track",
  INSUFFICIENT_DATA: "Insufficient data",
};

export function bandLabel(value) {
  if (!value) return "";
  return BAND_LABELS[value] || String(value).replaceAll("_", " ");
}
