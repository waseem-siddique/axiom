import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import ThemeSwitch from "../components/ThemeSwitch.jsx";
import BrandMark from "../components/BrandMark.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { EASE_GLIDE } from "../lib/motion.js";

const COPY = {
  STUDENT: {
    eyebrow: "Student sign-in",
    heading: "Your marks, your plan, your week.",
    lead: "Sign in with your college email to see the subjects that need work, the week built from them, and the notes your faculty published.",
    field: "College email",
    other: { to: "/login/faculty", label: "Faculty sign-in" },
  },
  FACULTY: {
    eyebrow: "Faculty sign-in",
    heading: "The class, sorted by who needs attention.",
    lead: "Sign in to import marks, read the analysis behind every flag, write unit notes, schedule a periodic test and follow a student through the term.",
    field: "College email",
    other: { to: "/login/student", label: "Student sign-in" },
  },
  ADMIN: {
    eyebrow: "Administrator sign-in",
    heading: "Classrooms, accounts, agents, and data health.",
    lead: "Manage classrooms, review AI activity, and inspect data quality.",
    field: "Administrator email",
    other: { to: "/login/faculty", label: "Faculty sign-in" },
  },
};

function homeForRole(role) {
  if (role === "ADMIN") return "/admin";
  if (role === "FACULTY") return "/faculty";
  return "/student";
}

export default function Login({ portal = "STUDENT" }) {
  const copy = COPY[portal] || COPY.STUDENT;
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const notice = location.state?.notice || "";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (user) navigate(homeForRole(user.role), { replace: true });
  }, [user, navigate]);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const account = await login(email, password, portal);
      navigate(homeForRole(account.role), { replace: true });
    } catch (problem) {
      setError(problem.message || "Could not sign in");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.05fr_minmax(0,1fr)]">
      <section
        className="relative hidden flex-col justify-between px-[clamp(2rem,5vw,4.5rem)] py-[clamp(2rem,5vw,3.5rem)] lg:flex"
        style={{ background: "var(--brand-bg)", color: "var(--brand-ink)" }}
      >
        <Link to="/" className="flex items-center gap-2.5" aria-label="AXIOM home">
          <BrandMark className="h-9 w-9" />
          <div>
            <p className="font-display text-[1.05rem] leading-tight">AXIOM</p>
            <p className="text-[0.66rem] uppercase tracking-[0.14em] opacity-70">KITS CSE</p>
          </div>
        </Link>

        <div className="max-w-[36ch]">
          <p className="text-[0.68rem] uppercase tracking-[0.14em] opacity-70">{copy.eyebrow}</p>
          <h1 className="mt-2 text-[clamp(1.75rem,2.4vw,2.35rem)] leading-[1.15]">{copy.heading}</h1>
          <p className="mt-4 text-[0.9rem] leading-relaxed opacity-85">{copy.lead}</p>
        </div>

        <div>
          <p className="text-[0.72rem] opacity-70">AI-supported classrooms and study plans</p>
        </div>
      </section>

      <section className="ambient-wash relative flex items-center justify-center px-[clamp(1rem,4vw,3rem)] py-[clamp(2rem,6vw,4rem)]">
        <div className="absolute right-[clamp(1rem,4vw,3rem)] top-[clamp(1rem,4vw,2rem)]">
          <ThemeSwitch />
        </div>

        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.24, ease: EASE_GLIDE }}
          className="w-full max-w-[23rem]"
        >
          <div className="mb-6 lg:hidden">
            <Link to="/" className="font-display text-xl">
              AXIOM
            </Link>
            <p className="text-[0.78rem] text-faint">{copy.eyebrow}</p>
          </div>

          <h2 className="text-[1.5rem]">
            {portal === "ADMIN" ? "Administrator sign-in" : portal === "FACULTY" ? "Faculty sign-in" : "Student sign-in"}
          </h2>
          <p className="mt-1 text-[0.85rem] text-soft">
            {portal === "ADMIN"
              ? "Department administrators use their provisioned email address."
              : portal === "FACULTY"
                ? "Faculty accounts use the college email address."
                : "Student accounts use the college email address."}
          </p>

          {notice ? (
            <p
              className="mt-5 rounded-lg border px-3 py-2 text-[0.82rem] leading-relaxed"
              style={{ borderColor: "var(--good)", background: "var(--good-soft)", color: "var(--good)" }}
            >
              {notice}
            </p>
          ) : null}

          <form className="mt-6 space-y-4" onSubmit={submit}>
            <div>
              <label className="label" htmlFor="email">
                {copy.field}
              </label>
              <input
                id="email"
                className="input"
                type="email"
                autoComplete="username"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="password">
                Password
              </label>
              <input
                id="password"
                className="input"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
                minLength={8}
              />
            </div>
            {error ? (
              <p className="text-sm" style={{ color: "var(--danger)" }}>
                {error}
              </p>
            ) : null}
            <button type="submit" className="btn btn-primary w-full" disabled={busy}>
              {busy ? "Signing in..." : "Sign in"}
            </button>
          </form>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3 text-[0.8rem]">
            <Link to={copy.other.to} className="link-quiet">
              {copy.other.label}
            </Link>
            <Link to="/" className="text-faint">
              Back to AXIOM
            </Link>
          </div>

          {portal === "FACULTY" ? <p className="mt-4 text-sm text-soft">New to AXIOM? <Link className="link-quiet" to="/signup/faculty">Create a faculty account</Link></p> : null}
          {portal === "STUDENT" ? <p className="mt-4 text-sm text-soft">First time here? <Link className="link-quiet" to="/signup/student">Join with your classroom code and roll number</Link></p> : null}
        </motion.div>
      </section>
    </div>
  );
}
