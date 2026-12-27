import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import SiteFooter from "../components/SiteFooter.jsx";
import { useAuth } from "../context/AuthContext.jsx";

const DEPARTMENTS = [
  ["CSE", "Computer Science and Engineering"],
  ["ECE", "Electronics and Communication Engineering"],
  ["EEE", "Electrical and Electronics Engineering"],
  ["AIM", "Artificial Intelligence and Machine Learning"],
  ["CIV", "Civil Engineering"],
  ["MEC", "Mechanical Engineering"],
  ["INF", "Information Technology"],
  ["CSD", "Computer Science and Data Science"],
];

export default function FacultySignup() {
  const { user, signupFaculty } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", email: "", password: "", department_code: "CSE", profession: "Asst. Prof" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (user) navigate(user.role === "FACULTY" ? "/classrooms" : "/", { replace: true });
  }, [user, navigate]);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await signupFaculty(form);
      navigate("/classrooms", { replace: true });
    } catch (problem) {
      setError(problem.message || "Could not create the faculty account");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b border-line px-4 py-3">
        <Link to="/" className="font-display text-xl">AXIOM</Link>
      </header>
      <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-10">
        <p className="eyebrow">Faculty onboarding · Step 1 of 2</p>
        <h1 className="mt-1 font-display text-3xl">Create your faculty account</h1>
        <p className="mt-2 max-w-prose text-sm text-soft">After creating your account, set up a classroom, choose its branch, semester and subject, and upload your class roster.</p>
        <form className="mt-6 grid gap-4 sm:grid-cols-2" onSubmit={submit}>
          <div><label className="label" htmlFor="faculty-name">Full name</label><input id="faculty-name" className="input" autoComplete="name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required minLength={2} /></div>
          <div><label className="label" htmlFor="faculty-email">Email</label><input id="faculty-email" className="input" type="email" autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required /></div>
          <div><label className="label" htmlFor="faculty-password">Password</label><input id="faculty-password" className="input" type="password" autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required minLength={8} /></div>
          <div><label className="label" htmlFor="faculty-profession">Profession</label><select id="faculty-profession" className="input" value={form.profession} onChange={(e) => setForm({ ...form, profession: e.target.value })}><option>Asst. Prof</option><option>Prof</option><option>Lecturer</option></select></div>
          <div className="sm:col-span-2"><label className="label" htmlFor="faculty-department">Department</label><select id="faculty-department" className="input" value={form.department_code} onChange={(e) => setForm({ ...form, department_code: e.target.value })}>{DEPARTMENTS.map(([code, name]) => <option key={code} value={code}>{name}</option>)}</select></div>
          {error ? <p className="text-sm text-[var(--danger)] sm:col-span-2" role="alert">{error}</p> : null}
          <div className="flex flex-wrap items-center gap-3 sm:col-span-2"><button className="btn btn-primary" disabled={busy}>{busy ? "Creating account…" : "Create account and continue"}</button><Link to="/login/faculty" className="link-quiet text-sm">Already have an account? Sign in</Link></div>
        </form>
      </main>
      <SiteFooter />
    </div>
  );
}
