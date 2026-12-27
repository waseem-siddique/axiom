import { useEffect, useState } from "react";
import { api } from "../lib/api.js";
import { usePersistentState, useScrollRestore } from "../lib/uiState.js";
import Badge from "../components/Badge.jsx";
import Drawer from "../components/Drawer.jsx";

// One column can also be "the marks for this one assessment", which is how a
// sheet with Mid 1 / Mid 2 / End Sem side by side is read.
const ASSESSMENT_OPTIONS = [
  ["MID_1", "Mid 1 marks"],
  ["MID_2", "Mid 2 marks"],
  ["ASSIGNMENT", "Assignment marks"],
  ["VIVA", "Viva marks"],
  ["QUIZ", "Quiz marks"],
  ["END_SEMESTER", "End semester marks"],
  ["LAB_WRITEUP", "Lab write-up marks"],
  ["LAB_VIVA", "Lab viva marks"],
  ["LAB_INTERNAL_EXAM", "Internal lab exam marks"],
  ["LAB_REPORT", "Lab report marks"],
  ["LAB_EXTERNAL_EXAM", "External lab exam marks"],
  ["DRAWING_DAY_TO_DAY", "Drawing day-to-day marks"],
  ["PROJECT_GUIDE", "Project guide marks"],
  ["PROJECT_REVIEW", "Project review marks"],
  ["PROJECT_EXTERNAL", "Project external marks"],
].map(([value, label]) => ({ value: `assessment:${value}`, label }));

const FIELD_LABELS = {
  "": "Ignore this column",
  roll_number: "Roll number",
  subject_code: "Subject code",
  subject_name: "Subject name",
  term: "Term",
  assessment: "Assessment (mid 1, end sem...)",
  marks: "Marks",
  max_marks: "Maximum marks",
  attendance_percent: "Attendance %",
  conducted: "Classes conducted",
  attended: "Classes attended",
};

const TEMPLATES = {
  MARKS: [
    ["Roll Number", "Subject Code", "Assessment", "Marks", "Attendance %"],
    ["24285A0501", "23CS28PC702", "Mid 1", "18", "72"],
    ["24285A0501", "23CS28PC702", "Mid 2", "22", "72"],
    ["24285A0501", "23CS28PC702", "End Sem", "41", "72"],
  ],
  ATTENDANCE: [
    ["Roll Number", "Subject Code", "Conducted", "Attended"],
    ["24285A0501", "23CS28PC702", "48", "41"],
  ],
};

function downloadTemplate(kind) {
  const rows = TEMPLATES[kind] || TEMPLATES.MARKS;
  const csv = rows.map((row) => row.map((cell) => `"${cell}"`).join(",")).join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = kind === "ATTENDANCE" ? "axiom-attendance-template.csv" : "axiom-marks-template.csv";
  link.click();
  URL.revokeObjectURL(url);
}

function ResultPanel({ result }) {
  if (!result) return null;
  const issues = result.issues || [];
  return (
    <div className="card card-pad">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-[1rem]">{result.dry_run ? "Check result" : "Import finished"}</h3>
        <Badge value={result.status} />
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {[
          ["Rows", result.total_rows],
          ["Will import", result.valid_rows],
          ["With a note", result.warning_rows],
          ["Rejected", result.rejected_rows],
        ].map(([label, value]) => (
          <div key={label} className="rounded-lg border border-line px-2 py-1.5">
            <p className="text-[0.72rem] text-faint">{label}</p>
            <p className="num text-lg">{value}</p>
          </div>
        ))}
      </div>
      <p className="mt-2 text-[0.78rem] text-faint">
        {result.dry_run
          ? "Nothing is saved yet. Fix any rejected rows in the file, or import the rows that passed."
          : `${result.affected_students} students updated and their performance snapshots recomputed.`}
      </p>
      {issues.length ? (
        <div className="mt-3 max-h-[22rem] overflow-auto">
          <table className="w-full min-w-[26rem] border-collapse text-left text-[0.8rem]">
            <thead className="sticky top-0 bg-surface">
              <tr className="border-b border-line">
                <th className="table-head py-1.5">Row</th>
                <th className="table-head py-1.5">Problem</th>
                <th className="table-head py-1.5">Detail</th>
              </tr>
            </thead>
            <tbody>
              {issues.map((issue) => (
                <tr key={`${issue.row_number}-${issue.issue_type}-${issue.detail}`} className="border-b border-line/60">
                  <td className="num py-1.5 pr-2">{issue.row_number}</td>
                  <td className="py-1.5 pr-2 text-[0.75rem] text-faint">{issue.issue_type.replaceAll("_", " ").toLowerCase()}</td>
                  <td className="py-1.5">{issue.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="mt-3 text-sm text-soft">Every row passed.</p>
      )}
    </div>
  );
}

export default function ImportPage() {
  const [kind, setKind] = usePersistentState("axiom:import:kind", "MARKS");
  const [mapping, setMapping] = usePersistentState("axiom:import:mapping", {});
  const [term, setTerm] = useState("");
  const [terms, setTerms] = useState([]);
  const [file, setFile] = useState(null);
  const [inspect, setInspect] = useState(null);
  const [preview, setPreview] = useState(null);
  const [committed, setCommitted] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState([]);
  const [openBatch, setOpenBatch] = useState(null);
  const [batchDetail, setBatchDetail] = useState(null);
  useScrollRestore("import");

  function loadHistory() {
    api.imports().then((payload) => setHistory(payload.batches)).catch(() => {});
  }

  useEffect(loadHistory, []);
  useEffect(() => {
    api.importTerms().then((payload) => setTerms(payload.terms)).catch((problem) => setError(problem.message));
  }, []);

  async function chooseFile(chosen) {
    setFile(chosen);
    setPreview(null);
    setCommitted(null);
    setError("");
    if (!chosen) return;
    setBusy(true);
    try {
      const payload = await api.inspectImport(chosen);
      setInspect(payload);
      setMapping(payload.suggested_mapping);
    } catch (problem) {
      setError(problem.message);
      setInspect(null);
    } finally {
      setBusy(false);
    }
  }

  async function run(dryRun) {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.runImport({ file, mapping, term, kind, dryRun });
      if (dryRun) {
        setPreview(result);
      } else {
        setCommitted(result);
        setPreview(null);
        loadHistory();
      }
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function showBatch(id) {
    setOpenBatch(id);
    setBatchDetail(null);
    try {
      setBatchDetail(await api.importBatch(id));
    } catch (problem) {
      setError(problem.message);
    }
  }

  const columns = inspect?.columns || [];

  return (
    <div className="space-y-5">
      <section className="card card-pad">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-lg">Upload a marks or attendance sheet</h2>
            <p className="mt-1 text-sm text-soft">
              CSV or Excel. Every row is checked against the R23 subject codes, the student roll numbers and
              the assessment pattern before anything is saved. A subject code is matched only within the student's branch.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-ghost" onClick={() => downloadTemplate("MARKS")}>
              Marks template
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => downloadTemplate("ATTENDANCE")}>
              Attendance template
            </button>
          </div>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label className="label" htmlFor="kind">
              What is in the file
            </label>
            <select
              id="kind"
              className="input"
              value={kind}
              onChange={(event) => {
                setKind(event.target.value);
                setPreview(null);
                setCommitted(null);
              }}
            >
              <option value="MARKS">Marks by assessment component</option>
              <option value="ATTENDANCE">Attendance (classes held and attended)</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="import-term">Academic term</label>
            <select id="import-term" className="input" value={term} onChange={(event) => {
              setTerm(event.target.value); setPreview(null); setCommitted(null);
            }}>
              <option value="">Current term</option>
              {terms.map((option) => <option key={option.name} value={option.name}>{option.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="file">
              File
            </label>
            <input
              id="file"
              type="file"
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              className="input file:mr-3 file:rounded-md file:border-0 file:bg-accent-soft file:px-2 file:py-1 file:text-sm file:text-accent"
              onChange={(event) => chooseFile(event.target.files?.[0] || null)}
            />
          </div>
        </div>

        {busy ? <p className="mt-3 text-sm text-faint">Reading the file...</p> : null}
        {error ? <p className="mt-3 text-sm text-danger">{error}</p> : null}
        {inspect ? (
          <p className="mt-2 text-[0.8rem] text-faint">
            {inspect.file_type} · {inspect.row_count} data rows · {columns.length} columns found
          </p>
        ) : null}
      </section>

      {inspect ? (
        <section className="card card-pad">
          <h2 className="text-lg">Match the columns</h2>
          <p className="mt-1 text-sm text-soft">
            We guessed from the header row. Change anything that looks wrong; the first rows are shown so you
            can check.
          </p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {columns.map((column) => (
              <div key={column} className="min-w-0">
                <p className="truncate text-[0.75rem] text-faint">{column}</p>
                <select
                  className="input"
                  aria-label={`Map column ${column}`}
                  value={mapping[column] || ""}
                  onChange={(event) => setMapping({ ...mapping, [column]: event.target.value })}
                >
                  <optgroup label="Fields">
                    {Object.entries(FIELD_LABELS).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Marks for one assessment">
                    {ASSESSMENT_OPTIONS.map((item) => (
                      <option key={item.value} value={item.value}>
                        {item.label}
                      </option>
                    ))}
                  </optgroup>
                </select>
                <p className="truncate text-[0.72rem] text-faint">
                  e.g. {inspect.sample_rows[0]?.[column] || "empty"}
                </p>
              </div>
            ))}
          </div>

          <div className="mt-4 border-t border-line pt-3">
            <p className="eyebrow">How the file was read</p>
            <p className="mt-1 text-[0.8rem] text-soft">
              Layout: {inspect.layout || "one row per assessment"}. The header row was found
              automatically, so a title row above the table does not shift the columns.
            </p>
            <ul className="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-2">
              {(inspect.mapping_notes || []).map((note) => (
                <li key={note.column} className="flex min-w-0 items-baseline gap-1.5 text-[0.78rem]">
                  <span className="max-w-[45%] truncate text-faint">{note.column}</span>
                  <span className="shrink-0 text-faint" aria-hidden="true">
                    &rarr;
                  </span>
                  <span
                    className="min-w-0 truncate"
                    style={{ color: note.field ? "var(--ink)" : "var(--ink-faint)" }}
                  >
                    {note.label}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" className="btn btn-primary" onClick={() => run(true)} disabled={busy || !file}>
              Check the file
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => run(false)}
              disabled={busy || !file || !preview}
              title={preview ? "" : "Check the file first"}
            >
              Import {preview ? preview.valid_rows : ""} rows
            </button>
          </div>
        </section>
      ) : null}

      <ResultPanel result={preview} />
      <ResultPanel result={committed} />

      <section className="card card-pad">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg">Past uploads</h2>
          <button type="button" className="btn btn-ghost" onClick={loadHistory}>
            Refresh
          </button>
        </div>
        {history.length === 0 ? (
          <p className="mt-2 text-sm text-faint">No imports yet.</p>
        ) : (
          <ul className="mt-3 divide-y divide-line">
            {history.map((batch) => (
              <li key={batch.id} className="py-2">
                <button
                  type="button"
                  className="flex w-full flex-wrap items-center justify-between gap-2 text-left"
                  onClick={() => showBatch(batch.id)}
                >
                  <span className="min-w-0">
                    <span className="block truncate text-[0.9rem]">{batch.filename}</span>
                    <span className="block text-[0.72rem] text-faint">
                      {batch.kind.toLowerCase()} · {batch.term || "no term"} ·{" "}
                      {batch.created_at ? new Date(batch.created_at).toLocaleString() : ""} · {batch.uploaded_by}
                    </span>
                  </span>
                  <span className="flex items-center gap-2">
                    <span className="num text-[0.78rem] text-soft">
                      {batch.valid_rows}/{batch.total_rows}
                    </span>
                    <Badge value={batch.status} />
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <Drawer open={Boolean(openBatch)} onClose={() => setOpenBatch(null)} title={batchDetail?.filename || "Import"}>
        {batchDetail ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <Badge value={batchDetail.status} />
              <span className="text-[0.8rem] text-faint">
                {batchDetail.valid_rows} imported · {batchDetail.warning_rows} with a note ·{" "}
                {batchDetail.rejected_rows} rejected
              </span>
            </div>
            <p className="text-[0.8rem] text-soft">
              Columns: {Object.entries(batchDetail.column_mapping || {}).map(([from, to]) => `${from} → ${to}`).join(", ") || "not recorded"}
            </p>
            <ul className="space-y-2">
              {(batchDetail.issues || []).map((issue) => (
                <li key={`${issue.row_number}-${issue.issue_type}`} className="rounded-lg border border-line p-2 text-[0.8rem]">
                  <p className="text-soft">
                    Row {issue.row_number} · {issue.issue_type.replaceAll("_", " ").toLowerCase()}
                  </p>
                  <p>{issue.detail}</p>
                </li>
              ))}
              {batchDetail.issues?.length === 0 ? <li className="text-sm text-faint">No issues recorded.</li> : null}
            </ul>
          </div>
        ) : (
          <p className="text-sm text-faint">Loading...</p>
        )}
      </Drawer>
    </div>
  );
}
