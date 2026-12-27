import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../lib/api.js";
import { ErrorNote } from "../components/PageBits.jsx";

export default function SearchPage() {
  const [params, setParams] = useSearchParams();
  const initialQ = params.get("q") || "";
  const [query, setQuery] = useState(initialQ);
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const q = (params.get("q") || "").trim();
    setQuery(q);
    if (!q) {
      setResults(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError("");
    api
      .globalSearch(q, 10)
      .then((res) => active && setResults(res))
      .catch((problem) => active && setError(problem.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [params]);

  function onSubmit(event) {
    event.preventDefault();
    const clean = query.trim();
    if (!clean) return;
    setParams({ q: clean });
  }

  return (
    <div className="space-y-6">
      <header className="border-b border-line pb-4">
        <p className="eyebrow">Workspace search</p>
        <h2 className="mt-1 text-[1.5rem] leading-tight">Search subjects, classrooms, students, and notes</h2>
        <form className="mt-4 flex flex-wrap gap-2" onSubmit={onSubmit}>
          <input
            className="input min-w-0 flex-1"
            placeholder="Type a subject code, student roll/name, classroom section, or note title..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            required
          />
          <button type="submit" className="btn btn-primary shrink-0" disabled={loading}>
            {loading ? "Searching..." : "Search"}
          </button>
        </form>
      </header>

      <ErrorNote message={error} />

      {!results && !loading ? (
        <p className="text-sm text-soft">
          Enter a keyword above. Results strictly obey your role and classroom scope.
        </p>
      ) : null}

      {results ? (
        <div className="grid gap-6 md:grid-cols-2">
          <section className="card card-pad space-y-2">
            <p className="eyebrow">R23 Subjects ({results.subjects?.length || 0})</p>
            {results.subjects?.length ? (
              <ul className="divide-y divide-line">
                {results.subjects.map((s) => (
                  <li key={s.id} className="py-2 text-sm">
                    <Link className="font-medium hover:text-accent" to={`/subjects?subject=${s.id}`}>
                      {s.code} · {s.name}
                    </Link>
                    <p className="text-xs text-faint">Semester {s.semester}</p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-soft">No matching subjects.</p>
            )}
          </section>

          <section className="card card-pad space-y-2">
            <p className="eyebrow">Classrooms ({results.classrooms?.length || 0})</p>
            {results.classrooms?.length ? (
              <ul className="divide-y divide-line">
                {results.classrooms.map((c) => (
                  <li key={c.id} className="py-2 text-sm">
                    <Link className="font-medium hover:text-accent" to={`/classrooms/${c.id}`}>
                      {c.subject_code} · Section {c.section} · {c.subject_name}
                    </Link>
                    <p className="text-xs text-faint">{c.term} · Semester {c.semester}</p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-soft">No matching classrooms in your scope.</p>
            )}
          </section>

          {results.students?.length ? (
            <section className="card card-pad space-y-2">
              <p className="eyebrow">Students ({results.students.length})</p>
              <ul className="divide-y divide-line">
                {results.students.map((st) => (
                  <li key={st.id} className="py-2 text-sm">
                    <span className="font-medium">{st.full_name}</span>
                    <p className="text-xs text-faint num">{st.roll_number} · Semester {st.semester}</p>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          <section className="card card-pad space-y-2">
            <p className="eyebrow">Notes ({results.notes?.length || 0})</p>
            {results.notes?.length ? (
              <ul className="divide-y divide-line">
                {results.notes.map((n) => (
                  <li key={n.id} className="py-2 text-sm">
                    <Link
                      className="font-medium hover:text-accent"
                      to={
                        n.classroom_id
                          ? `/classrooms/${n.classroom_id}`
                          : `/subjects?subject=${n.subject_id}${n.unit_no != null ? `&unit=${n.unit_no}` : ""}`
                      }
                    >
                      {n.subject_code} · {n.title}
                    </Link>
                    <p className="mt-0.5 text-xs text-soft">{n.snippet}</p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-soft">No matching notes in your scope.</p>
            )}
          </section>
        </div>
      ) : null}
    </div>
  );
}
