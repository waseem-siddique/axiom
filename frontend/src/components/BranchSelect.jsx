import { useEffect, useState } from "react";
import { api } from "../lib/api.js";

export default function BranchSelect({ id, value, onChange, onBranches, includeAll = false }) {
  const [branches, setBranches] = useState([]);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.branches().then(({ branches: rows }) => {
      if (active) {
        setBranches(rows);
        onBranches?.(rows);
      }
    }).catch((problem) => active && setError(problem.message));
    return () => { active = false; };
  }, [onBranches]);
  return (
    <div className="w-full min-w-0 sm:w-56">
      <label className="label" htmlFor={id}>Branch</label>
      <select className="input w-full" id={id} value={value} onChange={(event) => onChange(event.target.value)}>
        {includeAll && <option value="">All branches</option>}
        {!(includeAll && !value) && !branches.some((branch) => branch.code === value) && <option value={value}>{value}</option>}
        {branches.map((branch) => <option value={branch.code} key={branch.code}>{branch.code === "CSD" ? "CSE (Data Science)" : branch.code === "AIM" ? "AI & Machine Learning" : branch.name}</option>)}
      </select>
      {error && <p className="mt-1 text-xs text-danger">{error}</p>}
    </div>
  );
}
