import { useEffect, useState } from "react";
import { api } from "../lib/api.js";

export default function AssessmentPage() {
  const [schemes, setSchemes] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .schemes()
      .then((payload) => setSchemes(payload.schemes))
      .catch((problem) => setError(problem.message));
  }, []);

  if (error) return <p className="text-sm text-danger">{error}</p>;
  if (schemes.length === 0) return <p className="text-sm text-faint">Loading the assessment pattern...</p>;

  return (
    <div className="space-y-4">
      <section className="card card-pad">
        <h2 className="text-lg">How marks are counted</h2>
        <p className="mt-1 text-sm text-soft">
          Each course type has its own split. The weights below are stored in the database, so if the exam
          branch changes a mid-term weight it is a data change, not a code change.
        </p>
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        {schemes.map((scheme) => (
          <article key={scheme.id} className="card card-pad min-w-0">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="text-[1.05rem]">{scheme.name}</h3>
              <p className="num text-[0.8rem] text-faint">
                CIE {scheme.cie_max} + SEE {scheme.see_max} = {scheme.total}
              </p>
            </div>
            <p className="mt-1 text-[0.82rem] text-soft">{scheme.description}</p>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[20rem] border-collapse text-left text-[0.82rem]">
                <thead>
                  <tr className="border-b border-line">
                    <th className="table-head py-1.5">Component</th>
                    <th className="table-head py-1.5">Part</th>
                    <th className="table-head py-1.5 text-right">Out of</th>
                    <th className="table-head py-1.5 text-right">Counts</th>
                  </tr>
                </thead>
                <tbody>
                  {scheme.components.map((component) => (
                    <tr key={component.code} className="border-b border-line/60 last:border-0">
                      <td className="py-1.5 pr-2">
                        {component.name}
                        {component.aggregation_group ? (
                          <span className="ml-1 text-[0.7rem] text-faint">(averaged with the other mid)</span>
                        ) : null}
                      </td>
                      <td className="py-1.5 pr-2 text-[0.75rem] text-faint">{component.category}</td>
                      <td className="num py-1.5 text-right">{component.max_marks}</td>
                      <td className="num py-1.5 text-right text-soft">{component.weight}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-[0.75rem] text-faint">
              {scheme.see_max > 0
                ? `Pass needs ${scheme.min_cie_percent}% of the internal marks, ${scheme.min_see_percent}% of the semester end paper and ${scheme.min_total_percent}% overall.`
                : `Pass needs ${scheme.min_total_percent}% of the internal marks; there is no semester end paper.`}
            </p>
          </article>
        ))}
      </section>
    </div>
  );
}
