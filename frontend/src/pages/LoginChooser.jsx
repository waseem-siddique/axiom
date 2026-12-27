import { motion } from "motion/react";
import { Link } from "react-router-dom";
import BrandMark from "../components/BrandMark.jsx";
import Icon from "../components/Icon.jsx";
import SiteFooter from "../components/SiteFooter.jsx";
import ThemeSwitch from "../components/ThemeSwitch.jsx";
import { EASE_GLIDE } from "../lib/motion.js";
import { onSpotlightMove } from "../lib/uiState.js";

/**
 * Two doors, one page. A student and a faculty member sign in through separate
 * routes, and the server refuses an account at the wrong door, so the choice
 * here is a convenience rather than the only guard.
 */
export default function LoginChooser() {
  return (
    <div className="ambient-wash flex min-h-dvh flex-col">
      <header className="glass-header sticky top-0 z-20 border-b border-line">
        <div className="mx-auto flex w-full max-w-page items-center gap-3 px-[clamp(0.75rem,2.5vw,2rem)] py-2.5">
          <Link to="/" className="flex items-center gap-2.5">
            <BrandMark className="h-8 w-8" />
            <span className="font-display text-[1.05rem] leading-tight">AXIOM</span>
          </Link>
          <div className="ml-auto">
            <ThemeSwitch />
          </div>
        </div>
      </header>

      <motion.main
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.24, ease: EASE_GLIDE }}
        className="mx-auto w-full max-w-page flex-1 px-[clamp(0.75rem,2.5vw,2rem)] py-[clamp(2rem,5vw,3.5rem)]"
      >
        <p className="eyebrow">Sign in</p>
        <h1 className="mt-1 text-[clamp(1.6rem,1.2rem+1.4vw,2.2rem)]">Which account is this?</h1>
        <p className="mt-2 max-w-[56ch] text-[0.9rem] leading-relaxed text-soft">
          Sign in to your classroom workspace. Faculty can create an account and set up a class.
        </p>

        <div className="mt-6 grid gap-3 sm:grid-cols-2">
          <Link
            to="/login/student"
            onMouseMove={onSpotlightMove}
            className="group card card-interactive card-pad block"
          >
            <p className="eyebrow">Student</p>
            <p className="mt-1 font-display text-[1.15rem] leading-snug">My learning workspace</p>
            <p className="mt-1.5 text-[0.85rem] leading-relaxed text-soft">
              Join your class with its classroom code and access its quizzes, course materials and study support.
            </p>
            <p className="mt-3 inline-flex items-center gap-1.5 text-[0.8rem] link-quiet">
              <span>Student sign-in</span>
              <Icon name="arrow" size={14} className="transition-transform duration-150 group-hover:translate-x-0.5" />
            </p>
          </Link>

          <Link
            to="/login/faculty"
            onMouseMove={onSpotlightMove}
            className="group card card-interactive card-pad block"
          >
            <p className="eyebrow">Faculty</p>
            <p className="mt-1 font-display text-[1.15rem] leading-snug">Your class and course materials</p>
            <p className="mt-1.5 text-[0.85rem] leading-relaxed text-soft">
              Set up a classroom, upload course materials and roster, create quizzes and monitor student progress.
            </p>
            <p className="mt-3 inline-flex items-center gap-1.5 text-[0.8rem] link-quiet">
              <span>Faculty sign-in</span>
              <Icon name="arrow" size={14} className="transition-transform duration-150 group-hover:translate-x-0.5" />
            </p>
          </Link>
        </div>

        <p className="mt-5 text-sm text-soft">New student? <Link to="/signup/student" className="link-quiet">Join with your classroom code</Link></p>
        <p className="mt-2 text-sm text-soft">New faculty member? <Link to="/signup/faculty" className="link-quiet">Create your account</Link></p>

        <p className="mt-6 text-[0.8rem] text-soft">
          Department administration:{" "}
          <Link to="/login/admin" className="link-quiet">
            Administrator console sign-in
          </Link>
        </p>
      </motion.main>

      <SiteFooter />
    </div>
  );
}
