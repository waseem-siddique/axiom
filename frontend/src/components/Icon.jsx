const PATHS = {
  overview: "M3 3h7v7H3zM14 3h7v4h-7zM14 11h7v10h-7zM3 14h7v7H3z",
  students:
    "M8 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5M17 11a3 3 0 1 0 0-6M18 14.5c2.3.5 4 2.4 4 5.5",
  user: "M12 11.5a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4.5 20.5c0-3.6 3.3-6 7.5-6s7.5 2.4 7.5 6",
  logout: "M10 17l5-5-5-5M15 12H3M15 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4",
  upload: "M12 16V4m0 0 4.5 4.5M12 4 7.5 8.5M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3",
  download: "M12 4v12m0 0 4.5-4.5M12 16 7.5 11.5M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3",
  book: "M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5zM20 18v3H6.5",
  scale: "M12 4v16M6 8h12M6 8l-3 6h6zM18 8l-3 6h6z",
  menu: "M4 7h16M4 12h16M4 17h16",
  close: "M6 6l12 12M18 6 6 18",
  chevron: "M9 6l6 6-6 6",
  chevronDown: "M6 9l6 6 6-6",
  arrowLeft: "M19 12H5M11 6l-6 6 6 6",
  sun: "M12 8.2a3.8 3.8 0 1 0 0 7.6 3.8 3.8 0 0 0 0-7.6zM12 2v2.4M12 19.6V22M4.2 4.2l1.7 1.7M18.1 18.1l1.7 1.7M2 12h2.4M19.6 12H22M4.2 19.8l1.7-1.7M18.1 5.9l1.7-1.7",
  moon: "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z",
  auto: "M4 6h16v10H4zM9 20h6M12 16v4",
  plan: "M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 16h7",
  analysis: "M4 20V4M4 20h16M8 17v-5M12 17V7M16 17v-8M20 17v-3",
  refresh: "M20 12a8 8 0 1 1-2.5-5.8M20 4v4h-4",
  alert: "M12 4 3 20h18zM12 10v4.5M12 17.4v.1",
  alertCircle: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 8v5M12 16v.5",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v5M12 8v.5",
  check: "M5 12.5 9.5 17 19 7",
  checkCircle: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8.5 12.5l2.4 2.4 4.6-4.8",
  dot: "M12 10.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z",
  bell: "M6 9a6 6 0 1 1 12 0c0 4 1.5 5.5 1.5 5.5h-15S6 13 6 9zM9.5 18.5a2.6 2.6 0 0 0 5 0",
  note: "M5 4h9l5 5v11H5zM14 4v5h5M8.5 13h7M8.5 16.5h5",
  test: "M7 3h10v4H7zM5 7h14v14H5zM9 12l2 2 4-4M9 17h6",
  report: "M6 3h12v18H6zM9 8h6M9 12h6M9 16h3",
  flag: "M6 3v18M6 4h11l-2 4 2 4H6",
  filter: "M4 6h16l-6 7v5l-4 2v-7z",
  star: "M12 4l2.4 5 5.4.7-3.9 3.8 1 5.4-4.9-2.7-4.9 2.7 1-5.4L4.2 9.7 9.6 9z",
  quality: "M12 3l8 4v6c0 4.4-3.2 7.4-8 8-4.8-.6-8-3.6-8-8V7zM8.5 12l2.4 2.4 4.6-4.8",
  plus: "M12 5v14M5 12h14",
  arrow: "M5 12h14M13 6l6 6-6 6",
  send: "M22 2 11 13M22 2l-7 20-4-9-9-4 20-7z",
  copy: "M9 9h10v11H9zM5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1",
  edit: "M4 20h4l10.5-10.5a2.1 2.1 0 0 0-3-3L5 17v3zM13.5 7.5l3 3",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3",
  lock: "M6 11h12v9H6zM8 11V7a4 4 0 1 1 8 0v4",
  unlock: "M6 11h12v9H6zM8 11V7a4 4 0 0 1 7.6-1.7",
  moreVertical: "M12 5.5a1 1 0 1 0 0 .1M12 12a1 1 0 1 0 0 .1M12 18.5a1 1 0 1 0 0 .1",
  moreHorizontal: "M5.5 12a1 1 0 1 0 .1 0M12 12a1 1 0 1 0 .1 0M18.5 12a1 1 0 1 0 .1 0",
  stream: "M4 6h16M4 12h10M4 18h14",
  cohort: "M4 19h16M7 15V9M12 15V5M17 15v-4",
  cpu: "M7 7h10v10H7zM9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4",
  external: "M14 4h6v6M10 14 20 4M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5",
  settings:
    "M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4zM19.4 13.6l1.6 1.2-1.7 3-1.9-.7a6.9 6.9 0 0 1-1.6.9l-.3 2h-3.5l-.3-2a6.9 6.9 0 0 1-1.6-.9l-1.9.7-1.7-3 1.6-1.2a7 7 0 0 1 0-1.8L3 10.6l1.7-3 1.9.7a6.9 6.9 0 0 1 1.6-.9l.3-2h3.5l.3 2c.6.2 1.1.5 1.6.9l1.9-.7 1.7 3-1.6 1.2c.1.6.1 1.2 0 1.8z",
  spark: "M12 3v3.5M12 17.5V21M3 12h3.5M17.5 12H21M5.6 5.6l2.5 2.5M15.9 15.9l2.5 2.5M5.6 18.4l2.5-2.5M15.9 8.1l2.5-2.5",
};

export default function Icon({ name, size = 18, className = "" }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={`shrink-0 ${className}`}
    >
      <path d={PATHS[name] || PATHS.overview} />
    </svg>
  );
}
