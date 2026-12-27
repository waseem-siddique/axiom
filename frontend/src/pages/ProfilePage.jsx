import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";
import { ErrorNote, KeyValue } from "../components/PageBits.jsx";
import { bandLabel } from "../lib/bands.js";

export default function ProfilePage() {
  const { user } = useAuth();
  const { toast } = useFeedback();
  const [academic, setAcademic] = useState(null);
  const [classrooms, setClassrooms] = useState([]);
  const [avatar, setAvatar] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const faculty = user?.role === "FACULTY";
  const admin = user?.role === "ADMIN";
  const student = user?.role === "STUDENT";

  useEffect(() => {
    if (student) api.studentDashboard().then(setAcademic).catch(() => {});
    if (!admin) api.classrooms().then((data) => setClassrooms(data.classrooms || [])).catch((problem) => setError(problem.message));
    if (user?.avatar_url) api.avatar().then((image) => setAvatar(`data:${image.content_type};base64,${image.data}`)).catch(() => {});
  }, [student, admin, user?.id, user?.avatar_url]);

  async function upload(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setError(""); setMessage("");
    try {
      await api.uploadAvatar(file);
      const image = await api.avatar();
      setAvatar(`data:${image.content_type};base64,${image.data}`);
      window.dispatchEvent(new Event("axiom:avatar-updated"));
      setMessage("Profile photo updated.");
      toast.success("Profile photo updated.");
    } catch (problem) { setError(problem.message); toast.error(problem.message); }
  }

  const attention = academic?.attention;
  return (
    <div className="space-y-7">
      <header><p className="eyebrow">Account</p><h2 className="mt-1 text-[1.5rem]">Your profile</h2>
        <p className="mt-1 text-[0.85rem] text-soft">Your identity and academic details held by AXIOM.</p></header>
      <section className="panel flex flex-wrap items-center gap-4 p-4">
        <div className="grid h-16 w-16 shrink-0 place-items-center overflow-hidden rounded-full border border-line bg-accent-soft text-xl font-semibold text-accent">
          {avatar ? <img src={avatar} alt="Profile" className="h-full w-full object-cover" /> : user?.full_name?.split(/\s+/).map((part) => part[0]).slice(0, 2).join("")}
        </div>
        <div className="min-w-0 flex-1"><h3 className="truncate text-lg">{user?.full_name}</h3><p className="break-all text-sm text-soft">{user?.email}</p></div>
        <label className="btn btn-quiet cursor-pointer">Upload photo<input className="sr-only" type="file" accept="image/png,image/jpeg,image/webp" onChange={upload} /></label>
        <p className="w-full text-xs text-faint">PNG, JPEG or WebP; up to 2 MB.</p>
      </section>
      <ErrorNote message={error} />{message ? <p role="status" className="text-sm text-accent">{message}</p> : null}
      <section><h3 className="text-[1.05rem]">College record</h3><dl className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <KeyValue label="Role" value={admin ? "Administrator" : faculty ? "Faculty" : "Student"} />
        <KeyValue label={faculty ? "Employee code" : student ? "Roll number" : "Account ID"} value={faculty ? user?.employee_code : student ? user?.roll_number : user?.email} />
        <KeyValue label={faculty ? "Department" : "Branch"} value={user?.department_name || user?.branch || "-"} />
        <KeyValue label={faculty ? "Designation" : student ? "Semester" : "Scope"} value={faculty ? user?.designation : student && user?.semester ? `Semester ${user.semester}` : admin ? "Institution" : "-"} />
        {student ? <KeyValue label="Academic year" value={user?.academic_year || "Not set"} /> : null}
        {student ? <KeyValue label="Mentor" value={user?.mentor_name || academic?.student?.mentor_name || "Not assigned"} /> : null}
        {student && user?.batch_year ? <KeyValue label="Batch" value={String(user.batch_year)} /> : null}
      </dl></section>
      {!admin ? <section className="border-t border-line pt-5"><div className="flex flex-wrap items-baseline justify-between gap-2"><h3 className="text-[1.05rem]">Classrooms</h3><Link className="link-quiet text-sm" to={faculty ? "/classrooms" : "/student"}>Open classrooms</Link></div>
        {classrooms.length ? <ul className="mt-2 divide-y divide-line border-y border-line">{classrooms.map((classroom) => <li className="py-3" key={classroom.id}><Link className="font-medium hover:text-accent" to={`/classrooms/${classroom.id}`}>{classroom.subject_code} · Section {classroom.section} · {classroom.subject_name}</Link><p className="mt-0.5 text-xs text-faint">{classroom.term} · {classroom.academic_year}</p></li>)}</ul> : <p className="mt-2 text-sm text-soft">{faculty ? "No classrooms are active yet. Create one to bring a section together." : "No classrooms yet. Ask your faculty member for a join code, then open classrooms to enter it."}</p>}
      </section> : null}
      {student ? <section className="border-t border-line pt-5"><h3 className="text-[1.05rem]">Academic indicator</h3>
        {attention ? <><p className="mt-2 text-sm">{bandLabel(attention.level)} · score {Number(attention.score).toFixed(1)}</p><ul className="mt-2 list-disc pl-5 text-sm text-soft">{attention.reasons?.map((reason, index) => <li key={index}>{reason}</li>)}</ul><p className="mt-2 text-xs text-faint">This indicator follows your current classroom classification when one is available, and your term analysis otherwise.</p></> : <p className="mt-2 text-sm text-soft">No academic indicator is available yet.</p>}
      </section> : null}
    </div>
  );
}
