import { DEPARTMENT, TEAM } from "../lib/team.js";

/**
 * The footer under every signed-in page: the four names of the project team.
 * It sits at the end of the page, not fixed, so it never covers content on a
 * folded phone.
 */
export default function SiteFooter({ tone = "quiet" }) {
  return (
    <footer className="mx-auto w-full max-w-page px-[clamp(0.75rem,2.5vw,2rem)] pb-5 pt-2">
      <div className="border-t border-line pt-3">
        <p className="text-[0.7rem] uppercase tracking-[0.1em] text-faint">Project team</p>
        <ul className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1">
          {TEAM.map((member) => (
            <li key={member.roll} className="text-[0.76rem] text-soft">
              {member.name}
            </li>
          ))}
        </ul>
        <p className={`mt-2 text-[0.7rem] ${tone === "quiet" ? "text-faint" : "text-soft"}`}>
          AXIOM · {DEPARTMENT}
        </p>
      </div>
    </footer>
  );
}
