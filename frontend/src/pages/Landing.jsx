import { motion } from "motion/react";
import { Link } from "react-router-dom";
import SiteFooter from "../components/SiteFooter.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import ThemeSwitch from "../components/ThemeSwitch.jsx";
import BrandMark from "../components/BrandMark.jsx";
import Icon from "../components/Icon.jsx";
import { EASE_GLIDE } from "../lib/motion.js";
import { DEPARTMENT, GUIDE, PROJECT_TITLE, TEAM } from "../lib/team.js";
import { onSpotlightMove } from "../lib/uiState.js";

const STEPS = [
  {
    n: "01",
    title: "The department's own data goes in",
    body:
      "Marks and attendance arrive as a CSV or Excel sheet. AXIOM reads the columns, checks every row against the R23 course structure, and shows what it could not accept before anything is written.",
  },
  {
    n: "02",
    title: "Every subject gets a reason",
    body:
      "A risk score is computed from the marks, the attendance and the trend, and the reason is written out: below the pass mark, internals under the requirement, attendance under 75% and how many classes that is.",
  },
  {
    n: "03",
    title: "A plan a mentor can hand over",
    body:
      "The plan names the subjects to work on first, the syllabus unit to start at, and the actions with the numbers in them. It keeps its revision history, so a change of plan is visible, not silent.",
  },
  {
    n: "04",
    title: "The week, the day, the check-in",
    body:
      "Each session becomes a task on a day with a time on it. The student marks it done or missed, says how hard it felt, and missed work moves into the days that still have room.",
  },
  {
    n: "05",
    title: "The plan changes when the evidence does",
    body:
      "Check-ins, periodic test results and the student's own rating feed the next week. The change is explained, not applied quietly.",
  },
];

const MODULES = [
  "Student and faculty login, separate doors",
  "Academic dashboard and monitoring",
  "Marks and attendance import",
  "Syllabus and course content, with faculty notes",
  "Student performance analysis",
  "Intervention planning",
  "Target planner and gap analysis",
  "Weekly study plan, daily tasks and check-ins",
  "Periodic tests, reports and faculty follow-up",
  "Feedback, data quality and adaptive recommendations",
];

const NUMBERS = [
  { value: "8", label: "B.Tech branches in the R23 catalogue" },
  { value: "346", label: "syllabus units, with their real text" },
  { value: "27", label: "faculty accounts from the department" },
  { value: "6", label: "assessment schemes, CIE and SEE per course type" },
];

export default function Landing() {
  const { user } = useAuth();
  const dashboard = user ? (user.role === "FACULTY" ? "/faculty" : "/student") : null;

  return (
    <div className="min-h-dvh bg-paper bg-grid-subtle">
      <header className="glass-header sticky top-0 z-20 border-b border-line">
        <div className="mx-auto flex w-full max-w-page items-center gap-3 px-[clamp(0.75rem,2.5vw,2rem)] py-2.5">
          <BrandMark className="h-8 w-8" />
          <div className="hidden min-w-0 xs:block">
            <p className="font-display text-[1.05rem] leading-tight tracking-tight">AXIOM</p>
            <p className="truncate text-[0.64rem] uppercase tracking-[0.11em] text-faint">KITS CSE</p>
          </div>
          <nav className="ml-auto flex items-center gap-1.5">
            <span className="hidden sm:block">
              <ThemeSwitch />
            </span>
            {dashboard ? (
              <Link to={dashboard} className="btn btn-primary">
                Open dashboard
              </Link>
            ) : (
              <>
                {/* A folded phone gets one door; the chooser is one tap away. */}
                <Link to="/login" className="btn btn-primary xs:hidden">
                  Sign in
                </Link>
                <Link to="/login/student" className="btn btn-ghost hidden xs:inline-flex">
                  Student
                </Link>
                <Link to="/login/faculty" className="btn btn-primary hidden xs:inline-flex">
                  Faculty
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <main>
        <section className="ambient-wash mx-auto w-full max-w-page px-[clamp(0.75rem,2.5vw,2rem)] pb-[clamp(2rem,4vw,3.5rem)] pt-[clamp(2rem,5vw,4rem)]">
          <div className="ambient-orb -top-[6rem] right-[4vw]" aria-hidden="true" />
          <div className="grid gap-[clamp(1.5rem,3vw,3rem)] lg:grid-cols-[1.25fr_minmax(0,1fr)] lg:items-start">
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.36, ease: EASE_GLIDE }}
            >
              <p className="eyebrow">B.Tech CSE major project · 2026-27</p>
              <h1 className="mt-2 text-[clamp(2.1rem,1.4rem+3.4vw,3.6rem)] leading-[1.05] tracking-[-0.02em]">
                AXIOM
              </h1>
              <p className="mt-2 max-w-[34ch] font-display text-[clamp(1.05rem,0.9rem+0.8vw,1.45rem)] leading-snug text-soft">
                {PROJECT_TITLE}
              </p>
              <p className="mt-5 max-w-[62ch] text-[0.98rem] leading-relaxed text-soft">
                A student who is slipping is usually visible in the register weeks before the result
                shows it. AXIOM reads that register, says which subject is slipping and why, and turns
                it into a plan for the week that a mentor and a student can both see.
              </p>
              <div className="mt-7 flex flex-wrap gap-2.5">
                {dashboard ? (
                  <Link to={dashboard} className="group btn btn-primary">
                    <span>Open your dashboard</span>
                    <Icon name="arrow" size={15} className="transition-transform duration-150 group-hover:translate-x-0.5" />
                  </Link>
                ) : (
                  <>
                    <Link to="/login/student" className="group btn btn-primary">
                      <span>Student sign-in</span>
                      <Icon name="arrow" size={15} className="transition-transform duration-150 group-hover:translate-x-0.5" />
                    </Link>
                    <Link to="/login/faculty" className="btn btn-ghost">
                      Faculty sign-in
                    </Link>
                  </>
                )}
                <a href="#about" className="btn btn-quiet">
                  About the team
                </a>
              </div>
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, delay: 0.06, ease: EASE_GLIDE }}
              className="card card-interactive card-pad"
              onMouseMove={onSpotlightMove}
            >
              <p className="eyebrow">What it does, in one line</p>
              <p className="mt-2 font-display text-[1.1rem] leading-snug">
                Finds the subject that is slipping while there is still a term left to fix it.
              </p>
              <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-4">
                {NUMBERS.map((item) => (
                  <div key={item.label} className="stat">
                    <dd className="stat-value">{item.value}</dd>
                    <dt className="mt-0.5 text-[0.72rem] leading-snug text-faint">{item.label}</dt>
                  </div>
                ))}
              </dl>
              <p className="mt-4 border-t border-line pt-3 text-[0.75rem] leading-relaxed text-faint">
                The course catalogue and faculty directory use the official R23 syllabi and department pages from KITS Singapur.
              </p>
            </motion.div>
          </div>
        </section>

        <section className="border-y border-line bg-surface">
          <div className="mx-auto w-full max-w-page px-[clamp(0.75rem,2.5vw,2rem)] py-[clamp(1.75rem,3.5vw,3rem)]">
            <p className="eyebrow">How it works</p>
            <h2 className="mt-1 text-[clamp(1.4rem,1.1rem+1vw,2rem)]">From a marks sheet to a week that gets done</h2>
            <ol className="mt-6 grid gap-x-[clamp(1rem,2.5vw,2.5rem)] gap-y-5 md:grid-cols-2 xl:grid-cols-3">
              {STEPS.map((step, index) => (
                <motion.li
                  key={step.n}
                  initial={{ opacity: 0, y: 10 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, margin: "-60px" }}
                  transition={{ duration: 0.3, delay: index * 0.05, ease: EASE_GLIDE }}
                  className="border-t border-line pt-3 transition-colors duration-150 hover:border-line-strong"
                >
                  <p className="num text-[0.72rem] text-faint">{step.n}</p>
                  <h3 className="mt-1 text-[1.02rem] leading-snug">{step.title}</h3>
                  <p className="mt-1.5 text-[0.85rem] leading-relaxed text-soft">{step.body}</p>
                </motion.li>
              ))}
            </ol>
          </div>
        </section>

        <section className="mx-auto w-full max-w-page px-[clamp(0.75rem,2.5vw,2rem)] py-[clamp(1.75rem,3.5vw,3rem)]">
          <div className="grid gap-[clamp(1.5rem,3vw,3rem)] lg:grid-cols-2">
            <div>
              <p className="eyebrow">For a student</p>
              <h2 className="mt-1 text-[1.35rem]">You know where you stand, and what to do tonight</h2>
              <ul className="mt-3 space-y-2 text-[0.9rem] leading-relaxed text-soft">
                <li className="border-t border-line pt-2">
                  Your own target for the term, and the gap to it computed from your marks, not from a
                  feeling about them.
                </li>
                <li className="border-t border-line pt-2">
                  A week built around the subjects that need it, each session pointing at a real
                  syllabus unit, with no day over two hours.
                </li>
                <li className="border-t border-line pt-2">
                  A daily list with a check-in: done or missed, how hard it felt, how long it took.
                </li>
                <li className="border-t border-line pt-2">
                  Your faculty's unit notes, the periodic tests scheduled for you, and the reports your
                  mentor shares.
                </li>
              </ul>
            </div>
            <div>
              <p className="eyebrow">For a faculty member</p>
              <h2 className="mt-1 text-[1.35rem]">The class sorted by who needs attention, with the reason</h2>
              <ul className="mt-3 space-y-2 text-[0.9rem] leading-relaxed text-soft">
                <li className="border-t border-line pt-2">
                  Import marks and attendance from the sheet you already keep, with every rejected row
                  explained.
                </li>
                <li className="border-t border-line pt-2">
                  Every flagged student opens into the evidence, the plan and the week that was built
                  from it.
                </li>
                <li className="border-t border-line pt-2">
                  Write unit-wise or complete notes for a subject and publish them to the class.
                </li>
                <li className="border-t border-line pt-2">
                  Schedule a periodic test for exactly the students who are losing a subject, record the
                  marks, and see what moved.
                </li>
                <li className="border-t border-line pt-2">
                  Generate a report, share it with the student, and keep the follow-up on a date.
                </li>
              </ul>
            </div>
          </div>
        </section>

        <section className="border-y border-line bg-surface">
          <div className="mx-auto w-full max-w-page px-[clamp(0.75rem,2.5vw,2rem)] py-[clamp(1.75rem,3.5vw,3rem)]">
            <p className="eyebrow">The ten modules</p>
            <h2 className="mt-1 text-[clamp(1.3rem,1.05rem+0.9vw,1.8rem)]">What is inside</h2>
            <ol className="mt-5 grid gap-x-[clamp(1rem,2.5vw,2.5rem)] gap-y-1.5 sm:grid-cols-2">
              {MODULES.map((module, index) => (
                <motion.li
                  key={module}
                  initial={{ opacity: 0, x: -8 }}
                  whileInView={{ opacity: 1, x: 0 }}
                  viewport={{ once: true, margin: "-40px" }}
                  transition={{ duration: 0.26, delay: index * 0.03, ease: EASE_GLIDE }}
                  className="flex items-baseline gap-2.5 border-t border-line py-1.5 text-[0.88rem] text-soft"
                >
                  <span className="num w-6 shrink-0 text-[0.72rem] text-faint">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span>{module}</span>
                </motion.li>
              ))}
            </ol>
          </div>
        </section>

        <section
          id="about"
          className="mx-auto w-full max-w-page scroll-mt-[4.5rem] px-[clamp(0.75rem,2.5vw,2rem)] py-[clamp(1.75rem,3.5vw,3rem)]"
        >
          <p className="eyebrow">About us</p>
          <h2 className="mt-1 text-[clamp(1.3rem,1.05rem+0.9vw,1.8rem)]">The project team</h2>
          <p className="mt-2 max-w-[70ch] text-[0.9rem] leading-relaxed text-soft">
            Four students of the B.Tech Computer Science and Engineering programme, 2026-27 batch,
            working under a project guide in the department.
          </p>
          <ul className="mt-5 grid gap-x-[clamp(1rem,2.5vw,2.5rem)] gap-y-3 sm:grid-cols-2 xl:grid-cols-4">
            {TEAM.map((member, index) => (
              <motion.li
                key={member.roll}
                initial={{ opacity: 0, y: 10 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, margin: "-40px" }}
                transition={{ duration: 0.3, delay: index * 0.08, ease: EASE_GLIDE }}
                className="border-t border-line pt-2"
              >
                <p className="num text-[0.68rem] text-faint">
                  {String(index + 1).padStart(2, "0")}
                </p>
                <p className="mt-0.5 font-display text-[1rem] leading-snug">{member.name}</p>
                <p className="num mt-0.5 text-[0.74rem] text-faint">{member.roll}</p>
              </motion.li>
            ))}
          </ul>
          <dl className="mt-6 grid gap-x-[clamp(1rem,2.5vw,2.5rem)] gap-y-3 border-t border-line pt-3 sm:grid-cols-2">
            <div>
              <dt className="eyebrow">Project guide</dt>
              <dd className="mt-0.5 text-[0.9rem]">{GUIDE.name}</dd>
              <dd className="text-[0.78rem] text-faint">{GUIDE.role}</dd>
            </div>
            <div>
              <dt className="eyebrow">Department</dt>
              <dd className="mt-0.5 text-[0.9rem] leading-snug">{DEPARTMENT}</dd>
            </div>
          </dl>
        </section>
      </main>

      <div className="border-t border-line bg-surface">
        <div className="mx-auto w-full max-w-page px-[clamp(0.75rem,2.5vw,2rem)] py-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-[0.78rem] text-soft">Sign in to open your dashboard.</p>
            <div className="flex gap-2">
              {dashboard ? (
                <Link to={dashboard} className="btn btn-primary">
                  Open dashboard
                </Link>
              ) : (
                <>
                  <Link to="/login/student" className="btn btn-ghost">
                    Student
                  </Link>
                  <Link to="/login/faculty" className="btn btn-primary">
                    Faculty
                  </Link>
                </>
              )}
            </div>
          </div>
        </div>
        <SiteFooter tone="strong" />
      </div>
    </div>
  );
}
