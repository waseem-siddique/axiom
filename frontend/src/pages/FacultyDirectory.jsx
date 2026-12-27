import { useEffect, useState } from "react";
import { api } from "../lib/api.js";
import { ErrorNote } from "../components/PageBits.jsx";

export default function FacultyDirectory() {
  const [department, setDepartment] = useState("");
  const [search, setSearch] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    const timer = setTimeout(() => {
      api.facultyDirectory(department, search)
        .then((result) => active && setData(result))
        .catch((problem) => active && setError(problem.message))
        .finally(() => active && setLoading(false));
    }, 150);
    return () => { active = false; clearTimeout(timer); };
  }, [department, search]);
  return (
    <div className="space-y-4">
      <section className="card card-pad">
        <p className="eyebrow">KITS Singapur · Academic departments</p>
        <h1 className="mt-1 text-2xl">Faculty directory</h1>
        <p className="mt-2 text-sm text-soft">Names and designations as listed on the college department pages. These are directory entries, not AXIOM sign-in accounts.</p>
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <div className="w-full min-w-0 sm:w-56">
            <label className="label" htmlFor="directory-dept">Department</label>
            <select className="input w-full" id="directory-dept" value={department} onChange={(event) => setDepartment(event.target.value)}>
              <option value="">All departments</option>
              {(data?.departments || []).map((row) => <option key={row.code} value={row.code}>{row.name}</option>)}
            </select>
          </div>
          <div className="min-w-0 flex-1 basis-52">
            <label className="label" htmlFor="directory-search">Search</label>
            <input id="directory-search" className="input" placeholder="Name or designation" value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
          <p aria-live="polite" className="w-full text-xs text-faint lg:w-auto lg:pb-2">{loading ? "Loading…" : error ? "" : `${data?.count || 0} listings`}</p>
        </div>
      </section>
      <ErrorNote message={error} />
      {data?.count === 0 && !loading && !error && <p className="text-sm text-soft">No faculty match those filters.</p>}
      {data?.count > 0 && !error && <section className="card card-pad" aria-label="Faculty listings">
        <ul className="divide-y divide-line">
          {data.faculty.map((person) => <li key={person.id} className="grid min-w-0 gap-1 py-2 sm:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)_minmax(0,1fr)] sm:gap-4">
            <span className="break-words text-[0.88rem] font-medium">{person.name}</span>
            <span className="break-words text-[0.8rem] text-soft">{person.designation}</span>
            <a href={person.source_url} className="break-words text-[0.8rem] text-soft underline" target="_blank" rel="noreferrer">{person.department_name}</a>
          </li>)}
        </ul>
      </section>}
    </div>
  );
}
