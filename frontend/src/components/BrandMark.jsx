export default function BrandMark({ className = "h-7 w-7", radiusClass = "rounded-[7px]" }) {
  return (
    <span
      className={`relative grid shrink-0 place-items-center bg-accent text-on-accent shadow-sm ${radiusClass} ${className}`}
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        className="h-[68%] w-[68%]"
        xmlns="http://www.w3.org/2000/svg"
      >
        <path
          d="M12 3.25L4.75 19.75H7.85L12 10.1L16.15 19.75H19.25L12 3.25Z"
          fill="currentColor"
        />
        <path
          d="M8.55 15.6H15.45"
          stroke="currentColor"
          strokeWidth="2.15"
          strokeLinecap="round"
        />
        <circle cx="12" cy="12.5" r="1.15" fill="currentColor" opacity="0.88" />
      </svg>
    </span>
  );
}
