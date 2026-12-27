import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import SiteFooter from "../components/SiteFooter.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

export default function StudentSignup() {
  const { user, signupStudent } = useAuth();
  const navigate = useNavigate();
  const [classroomCode, setClassroomCode] = useState("");
  const [students, setStudents] = useState([]);
  const [rollNumber, setRollNumber] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (user) navigate(user.role === "STUDENT" ? "/student" : "/", { replace: true });
  }, [user, navigate]);

  async function loadRoster(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const result = await api.studentRoster(classroomCode.trim().toUpperCase());
      setStudents(result.students || []);
      setRollNumber(result.students?.[0]?.roll_number || "");
      if (!result.students?.length) setError("No unclaimed student rows were found. Check the code or ask faculty to upload the roster.");
    } catch (problem) {
      setStudents([]);
      setRollNumber("");
      setError(problem.message || "Could not load that classroom roster.");
    } finally {
      setBusy(false);
    }
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await signupStudent({
        classroom_code: classroomCode.trim().toUpperCase(),
        roll_number: rollNumber,
        email,
        password,
      });
      navigate("/student", { replace: true });
    } catch (problem) {
      setError(problem.message || "Could not claim this student account.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b border-line px-4 py-3">
        <Link to="/" className="font-display text-xl">AXIOM</Link>
      </header>
      <main className="mx-auto w-full max-w-xl flex-1 px-4 py-10">
        <p className="eyebrow">Student onboarding</p>
        <h1 className="mt-1 font-display text-3xl">Join your classroom</h1>
        <p className="mt-2 text-sm text-soft">Use the classroom code from your faculty member, choose your roll number, and set your sign-in details.</p>

        <form className="mt-6 space-y-4" onSubmit={students.length ? submit : loadRoster}>
          <div>
            <label className="label" htmlFor="student-classroom-code">Classroom code</label>
            <div className="flex gap-2">
              <input id="student-classroom-code" className="input min-w-0 flex-1 font-mono uppercase" value={classroomCode}
                onChange={(event) => { setClassroomCode(event.target.value.toUpperCase().slice(0, 8)); setStudents([]); setRollNumber(""); }}
                required minLength={8} maxLength={8} autoComplete="off" />
              <button type="button" className="btn btn-quiet" disabled={busy || classroomCode.length !== 8} onClick={loadRoster}>
                {busy && !students.length ? "Loading..." : "Load roster"}
              </button>
            </div>
          </div>

          {students.length > 0 ? (
            <>
              <div>
                <label className="label" htmlFor="student-roll-number">Your roll number</label>
                <select id="student-roll-number" className="input" value={rollNumber} onChange={(event) => setRollNumber(event.target.value)} required>
                  {students.map((student) => <option key={student.roll_number} value={student.roll_number}>{student.roll_number} · {student.full_name}</option>)}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="student-signup-email">Email</label>
                <input id="student-signup-email" className="input" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
                <p className="mt-1 text-xs text-faint">If faculty added an email to your roster row, use that address.</p>
              </div>
              <div>
                <label className="label" htmlFor="student-signup-password">Create a password</label>
                <input id="student-signup-password" className="input" type="password" autoComplete="new-password" minLength={8} value={password} onChange={(event) => setPassword(event.target.value)} required />
              </div>
            </>
          ) : null}

          {error ? <p className="text-sm text-[var(--danger)]" role="alert">{error}</p> : null}
          {students.length > 0 ? <button className="btn btn-primary" disabled={busy || !rollNumber}>{busy ? "Creating account..." : "Claim roster row and continue"}</button> : null}
        </form>
        <p className="mt-5 text-sm text-soft">Already set up? <Link className="link-quiet" to="/login/student">Sign in</Link></p>
      </main>
      <SiteFooter />
    </div>
  );
}
