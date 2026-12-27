import { useEffect, useMemo, useState } from "react";
import { Empty, ErrorNote, Loading, Notice, Section, formatDate } from "../components/PageBits.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import BranchSelect from "../components/BranchSelect.jsx";
import { api } from "../lib/api.js";

function NoteBody({ text }) {
  const paragraphs = text.split(/\n{2,}/);
  return (
    <div className="space-y-2">
      {paragraphs.map((paragraph, index) => (
        <p key={index} className="whitespace-pre-line text-[0.86rem] leading-relaxed text-soft">
          {paragraph}
        </p>
      ))}
    </div>
  );
}

function StudentNotes() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState({});

  useEffect(() => {
    api
      .studentNotes()
      .then(setData)
      .catch((problem) => setError(problem.message));
  }, []);

  if (!data) return error ? <ErrorNote message={error} /> : <Loading />;

  return (
    <div>
      <p className="eyebrow">Faculty notes</p>
      <h1 className="mt-0.5 text-[1.35rem]">What your teachers wrote for you</h1>
      <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
        Unit-wise notes and complete subject summaries, published by the faculty of this department.
        A note appears here once it is published, not while it is still a draft.
      </p>

      <ErrorNote message={error} />

      {data.count === 0 ? (
        <Empty>
          No notes have been published for your semester yet. They appear here as soon as a faculty
          member publishes one for a subject you are taking.
        </Empty>
      ) : (
        data.subjects.map((group) => (
          <Section
            key={group.subject_id}
            eyebrow={`${group.subject_code} · semester ${group.notes[0]?.semester ?? ""}`}
            title={group.subject_name}
            lead={
              group.units_covered.length
                ? `Units covered so far: ${group.units_covered.join(", ")}`
                : "Complete subject notes"
            }
          >
            <ul className="divide-y divide-line">
              {group.notes.map((note) => {
                const isOpen = open[note.id] ?? false;
                return (
                  <li key={note.id} className="py-2.5">
                    <button
                      type="button"
                      className="flex w-full items-baseline justify-between gap-3 text-left"
                      onClick={() => setOpen((current) => ({ ...current, [note.id]: !isOpen }))}
                      aria-expanded={isOpen}
                    >
                      <span className="min-w-0">
                        <span className="block text-[0.9rem] font-medium leading-snug">{note.title}</span>
                        <span className="mt-0.5 block text-[0.74rem] text-faint">
                          {note.scope} · {note.author_name} · {formatDate(note.published_at || note.updated_at)}
                        </span>
                      </span>
                      <span className="shrink-0 text-[0.72rem] text-faint">{isOpen ? "Hide" : "Read"}</span>
                    </button>
                    {isOpen ? (
                      <div className="mt-2 border-l-2 pl-3" style={{ borderColor: "var(--line-strong)" }}>
                        <NoteBody text={note.body} />
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </Section>
        ))
      )}
    </div>
  );
}

function FacultyNotes() {
  const { user } = useAuth();
  const { confirm, toast } = useFeedback();
  const [branch, setBranch] = useState(user?.branch === "HS" ? "CSE" : (user?.branch || "CSE"));
  const [semester, setSemester] = useState(7);
  const [subjects, setSubjects] = useState([]);
  const [subjectId, setSubjectId] = useState("");
  const [units, setUnits] = useState([]);
  const [notes, setNotes] = useState(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ title: "", body: "", unit_no: "", published: true });
  const [editing, setEditing] = useState(null);

  useEffect(() => {
    let active = true;
    api
      .subjects(semester, "", branch)
      .then((data) => {
        if (!active) return;
        // Core subjects first: an elective may have no marks for anyone yet, and
        // opening on one makes the screen look empty for no reason.
        const ordered = [...(data.subjects || [])].sort(
          (a, b) => Number(a.is_elective) - Number(b.is_elective) || a.semester - b.semester,
        );
        setSubjects(ordered);
        setSubjectId(ordered[0]?.id || "");
      })
      .catch((problem) => active && setError(problem.message));
    return () => { active = false; };
  }, [branch, semester]);

  useEffect(() => {
    if (!subjectId) return;
    setError("");
    api
      .facultyNotes(subjectId)
      .then(setNotes)
      .catch((problem) => setError(problem.message));
    api
      .subjectUnits(subjectId)
      .then((data) => setUnits(data.units || []))
      .catch(() => setUnits([]));
  }, [subjectId]);

  const subject = useMemo(
    () => subjects.find((item) => item.id === subjectId) || null,
    [subjects, subjectId],
  );

  function reload() {
    if (!subjectId) return;
    api.facultyNotes(subjectId).then(setNotes).catch((problem) => setError(problem.message));
  }

  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setSaved("");
    try {
      const payload = {
        subject_id: subjectId,
        title: form.title,
        body: form.body,
        unit_no: form.unit_no === "" ? null : Number(form.unit_no),
        published: form.published,
      };
      if (editing) {
        await api.updateNote(editing, {
          title: payload.title,
          body: payload.body,
          unit_no: payload.unit_no,
          published: payload.published,
          move_scope: true,
        });
        setSaved("Note updated.");
      } else {
        await api.createNote(payload);
        setSaved(form.published ? "Note saved and published to the class." : "Note saved as a draft.");
      }
      setForm({ title: "", body: "", unit_no: "", published: true });
      setEditing(null);
      reload();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function togglePublish(note) {
    try {
      await api.publishNote(note.id, !note.published);
      reload();
    } catch (problem) {
      setError(problem.message);
    }
  }

  async function remove(note) {
    const ok = await confirm({
      title: "Delete note?",
      message: `Remove "${note.title}" from this subject?`,
      confirmLabel: "Delete",
      tone: "danger",
    });
    if (!ok) return;
    try {
      await api.deleteNote(note.id);
      reload();
      toast.success("Note deleted.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    }
  }

  function startEdit(note) {
    setEditing(note.id);
    setForm({
      title: note.title,
      body: note.body,
      unit_no: note.unit_no ?? "",
      published: note.published,
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  return (
    <div>
      <p className="eyebrow">Notes</p>
      <h1 className="mt-0.5 text-[1.35rem]">Write the notes your students will actually open</h1>
      <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
        A note can belong to one unit or to the whole subject. Students see a note only after it is
        published, so a draft can sit until the examples are checked.
      </p>

      <div className="mt-4 flex flex-wrap items-end gap-2">
        <BranchSelect id="note-branch" value={branch} onChange={(value) => { setSubjects([]); setSubjectId(""); setNotes(null); setUnits([]); setEditing(null); setForm({ title: "", body: "", unit_no: "", published: true }); setBranch(value); }} />
        <div className="w-24">
          <label className="label" htmlFor="note-semester">Semester</label>
          <select className="input" id="note-semester" value={semester} onChange={(event) => { setSubjects([]); setSubjectId(""); setNotes(null); setUnits([]); setEditing(null); setForm({ title: "", body: "", unit_no: "", published: true }); setSemester(Number(event.target.value)); }}>
            {Array.from({ length: 8 }, (_, i) => <option key={i + 1} value={i + 1}>{i + 1}</option>)}
          </select>
        </div>
        <div className="min-w-0 flex-1 basis-52">
          <label className="label" htmlFor="note-subject">
            Subject
          </label>
          <select
            id="note-subject"
            className="input"
            value={subjectId}
            onChange={(event) => {
              setSubjectId(event.target.value);
              setEditing(null);
              setForm({ title: "", body: "", unit_no: "", published: true });
            }}
          >
            {subjects.map((item) => (
              <option key={item.id} value={item.id}>
                Semester {item.semester} · {item.code} {item.name}
              </option>
            ))}
          </select>
        </div>
        {subject ? (
          <p className="pb-2 text-[0.76rem] text-faint">
            {subject.course_type} · {subject.credits} credits · {subject.units} units
          </p>
        ) : null}
      </div>

      <ErrorNote message={error} />
      <Notice message={saved} />

      <Section eyebrow={editing ? "Editing a note" : "New note"} title={editing ? "Change and save" : "Write"}>
        <form className="space-y-3" onSubmit={save}>
          <div className="grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <div>
              <label className="label" htmlFor="note-title">
                Title
              </label>
              <input
                id="note-title"
                className="input"
                value={form.title}
                onChange={(event) => setForm({ ...form, title: event.target.value })}
                placeholder="Unit 2 - the worked examples, in order"
                required
                maxLength={200}
              />
            </div>
            <div>
              <label className="label" htmlFor="note-unit">
                Unit
              </label>
              <select
                id="note-unit"
                className="input"
                value={form.unit_no}
                onChange={(event) => setForm({ ...form, unit_no: event.target.value })}
              >
                <option value="">Complete subject</option>
                {units.map((unit) => (
                  <option key={unit.unit_no} value={unit.unit_no}>
                    Unit {unit.unit_no}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="label" htmlFor="note-body">
              Note
            </label>
            <textarea
              id="note-body"
              className="input min-h-[9rem]"
              value={form.body}
              onChange={(event) => setForm({ ...form, body: event.target.value })}
              placeholder="What to read first, what the paper usually asks, and the practice to do before the next class."
              required
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="flex items-center gap-2 text-[0.84rem] text-soft">
              <input
                type="checkbox"
                checked={form.published}
                onChange={(event) => setForm({ ...form, published: event.target.checked })}
              />
              Publish to students now
            </label>
            <div className="flex gap-2">
              {editing ? (
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => {
                    setEditing(null);
                    setForm({ title: "", body: "", unit_no: "", published: true });
                  }}
                >
                  Cancel
                </button>
              ) : null}
              <button type="submit" className="btn btn-primary" disabled={busy || !subjectId}>
                {busy ? "Saving..." : editing ? "Save changes" : "Save note"}
              </button>
            </div>
          </div>
        </form>
      </Section>

      <Section
        eyebrow="This subject"
        title={notes ? `${notes.count} note(s), ${notes.published} published` : ""}
      >
        {!notes ? (
          <Loading />
        ) : notes.notes.length === 0 ? (
          <Empty>No notes for this subject yet.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {notes.notes.map((note) => (
              <li key={note.id} className="py-2.5">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[0.9rem] font-medium leading-snug">{note.title}</span>
                    <span className="mt-0.5 block text-[0.74rem] text-faint">
                      {note.scope} · {note.author_name} ·{" "}
                      {note.published ? "published" : "draft"}
                      {note.updated_at ? ` · ${formatDate(note.updated_at)}` : ""}
                    </span>
                  </span>
                  <div className="flex shrink-0 gap-1">
                    <button type="button" className="btn btn-quiet text-[0.74rem]" onClick={() => startEdit(note)}>
                      Edit
                    </button>
                    <button
                      type="button"
                      className="btn btn-quiet text-[0.74rem]"
                      onClick={() => togglePublish(note)}
                    >
                      {note.published ? "Unpublish" : "Publish"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-quiet text-[0.74rem]"
                      onClick={() => remove(note)}
                      style={{ color: "var(--danger)" }}
                    >
                      Delete
                    </button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}

export default function NotesPage() {
  const { user } = useAuth();
  return user?.role === "FACULTY" ? <FacultyNotes /> : <StudentNotes />;
}
