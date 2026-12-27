import Drawer from "../Drawer.jsx";

export default function QuizDrawer({
  activeQuiz,
  onCloseQuiz,
  faculty,
  quizAnswers,
  onAnswer,
  onSubmitQuiz,
  quizResult,
  selectedTest,
  onCloseTest,
  testMarks,
  onChangeTestMark,
  onSaveTestResults,
  busy,
}) {
  const open = Boolean(activeQuiz || selectedTest);
  const title = activeQuiz
    ? activeQuiz.title
    : selectedTest
      ? `${selectedTest.title} · Results`
      : "Quiz";

  const handleClose = () => {
    if (activeQuiz) onCloseQuiz();
    else if (selectedTest) onCloseTest();
  };

  return (
    <Drawer open={open} onClose={handleClose} title={title}>
      {activeQuiz ? (
        <div className="space-y-4">
          <div className="rounded-xl border border-line bg-surface p-3.5">
            <p className="eyebrow">{activeQuiz.syllabus_scope}</p>
            <p className="mt-1 text-sm text-soft">
              {faculty
                ? "Faculty preview · correct answers highlighted"
                : `${activeQuiz.questions?.length || 0} topic questions · ${activeQuiz.max_marks} marks`}
            </p>
          </div>

          {quizResult || activeQuiz.attempted ? (
            <div
              className="rounded-xl border p-3.5 text-sm"
              style={{
                borderColor: "var(--good)",
                background: "var(--good-soft)",
                color: "var(--good)",
              }}
            >
              <p className="font-semibold">
                Your score:{" "}
                {quizResult?.percent != null
                  ? `${quizResult.percent}%`
                  : quizResult?.marks != null
                    ? `${((quizResult.marks / quizResult.max_marks) * 100).toFixed(0)}%`
                    : "Submitted"}
              </p>
              <p className="mt-0.5 text-xs text-ink">Review each answer and explanation below.</p>
            </div>
          ) : null}

          {faculty ? (
            <div className="space-y-3">
              {activeQuiz.questions.map((question, index) => (
                <article
                  className="rounded-xl border border-line bg-surface p-3.5"
                  key={question.id}
                >
                  <p className="font-medium text-ink">
                    {index + 1}. {question.question}
                  </p>
                  <ol className="mt-2 space-y-1 pl-4 text-sm">
                    {question.options.map((option, optionIndex) => (
                      <li
                        className={
                          optionIndex === question.correct_option
                            ? "font-medium text-accent"
                            : "text-soft"
                        }
                        key={`${question.id}-${optionIndex}`}
                      >
                        {option}
                        {optionIndex === question.correct_option ? " · correct" : ""}
                      </li>
                    ))}
                  </ol>
                  {question.explanation ? (
                    <p className="mt-2 border-t border-line pt-2 text-xs text-faint">
                      {question.explanation}
                    </p>
                  ) : null}
                </article>
              ))}
            </div>
          ) : null}

          {!faculty && !quizResult && !activeQuiz.attempted ? (
            <form className="space-y-4" onSubmit={onSubmitQuiz}>
              {activeQuiz.questions.map((question, index) => (
                <fieldset
                  className="rounded-xl border border-line bg-surface p-3.5"
                  key={question.id}
                  required
                >
                  <legend className="font-medium text-ink">
                    {index + 1}. {question.question}
                  </legend>
                  <div className="mt-2.5 space-y-2">
                    {question.options.map((option, optionIndex) => {
                      const checked = quizAnswers[question.id] === optionIndex;
                      return (
                        <label
                          className={`flex cursor-pointer items-start gap-2.5 rounded-lg border px-3 py-2 text-sm transition-colors duration-150 ${
                            checked
                              ? "border-accent bg-accent-soft text-ink shadow-sm"
                              : "border-line bg-paper text-soft hover:border-line-strong hover:text-ink"
                          }`}
                          key={`${question.id}-${optionIndex}`}
                        >
                          <input
                            type="radio"
                            className="mt-0.5 accent-[var(--accent)]"
                            name={question.id}
                            value={optionIndex}
                            checked={checked}
                            onChange={() => onAnswer(question.id, optionIndex)}
                            required
                          />
                          <span>{option}</span>
                        </label>
                      );
                    })}
                  </div>
                </fieldset>
              ))}
              <button className="btn btn-primary w-full" disabled={busy}>
                {busy ? "Scoring…" : "Submit quiz"}
              </button>
            </form>
          ) : null}

          {!faculty && (quizResult || activeQuiz.attempted) ? (
            <div className="space-y-3">
              {activeQuiz.questions.map((question, index) => {
                const saved = (quizResult?.results || quizResult?.answers || []).find(
                  (answer) => answer.question_id === question.id,
                );
                const correctOption = saved?.correct_option ?? question.correct_option;
                return (
                  <article
                    className="rounded-xl border border-line bg-surface p-3.5"
                    key={question.id}
                  >
                    <p className="font-medium text-ink">
                      {index + 1}. {question.question}
                    </p>
                    <ol className="mt-2 space-y-1 pl-4 text-sm">
                      {question.options.map((option, optionIndex) => (
                        <li
                          className={
                            optionIndex === correctOption
                              ? "font-medium text-accent"
                              : optionIndex === saved?.selected_option
                                ? "font-medium text-warn"
                                : "text-soft"
                          }
                          key={`${question.id}-${optionIndex}`}
                        >
                          {option}
                          {optionIndex === correctOption
                            ? " · correct"
                            : optionIndex === saved?.selected_option
                              ? " · your answer"
                              : ""}
                        </li>
                      ))}
                    </ol>
                    <p className="mt-2 border-t border-line pt-2 text-xs text-faint">
                      {saved?.explanation || question.explanation}
                    </p>
                  </article>
                );
              })}
            </div>
          ) : null}
        </div>
      ) : selectedTest ? (
        <div className="space-y-4">
          <div className="rounded-xl border border-line bg-surface p-3.5">
            <p className="eyebrow">
              {selectedTest.kind} · {selectedTest.syllabus_scope || selectedTest.title}
            </p>
            <p className="mt-1 text-sm text-soft">Max marks: {selectedTest.max_marks}</p>
          </div>

          {faculty ? (
            Number(selectedTest.questions_count) > 0 ? (
              <div className="space-y-3">
                <p className="rounded-xl border border-line bg-surface p-3 text-xs leading-relaxed text-soft">
                  Quiz marks are recorded automatically from each student&apos;s submitted answers
                  and cannot be edited by faculty. To update exam marks, upload a marks list from
                  the Marks tab.
                </p>
                <div className="overflow-x-auto rounded-xl border border-line bg-surface">
                  <table className="w-full min-w-[26rem] border-collapse text-sm">
                    <thead>
                      <tr className="border-b border-line text-left">
                        <th className="table-head px-3 py-2.5">Student</th>
                        <th className="table-head px-3 py-2.5">Roll</th>
                        <th className="table-head px-3 py-2.5">Marks</th>
                        <th className="table-head px-3 py-2.5">Percent</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedTest.results.map((row) => (
                        <tr className="border-b border-line last:border-0" key={row.student_id}>
                          <td className="px-3 py-2">{row.full_name}</td>
                          <td className="num px-3 py-2 text-xs text-soft">{row.roll_number}</td>
                          <td className="num px-3 py-2">
                            {row.marks == null
                              ? "Not attempted"
                              : `${row.marks} / ${selectedTest.max_marks}`}
                          </td>
                          <td className="num px-3 py-2">
                            {row.percent == null ? "Pending" : `${row.percent.toFixed(1)}%`}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <form onSubmit={onSaveTestResults} className="space-y-3">
                <div className="overflow-x-auto rounded-xl border border-line bg-surface">
                  <table className="w-full min-w-[30rem] border-collapse text-sm">
                    <thead>
                      <tr className="border-b border-line text-left">
                        <th className="table-head px-3 py-2">Student</th>
                        <th className="table-head px-3 py-2">Roll</th>
                        <th className="table-head px-3 py-2">Before</th>
                        <th className="table-head px-3 py-2">Marks / {selectedTest.max_marks}</th>
                        <th className="table-head px-3 py-2">After</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedTest.results.map((row) => (
                        <tr className="border-b border-line last:border-0" key={row.student_id}>
                          <td className="px-3 py-2">{row.full_name}</td>
                          <td className="num px-3 py-2 text-xs text-soft">{row.roll_number}</td>
                          <td className="num px-3 py-2">
                            {row.baseline_percent == null
                              ? "—"
                              : `${row.baseline_percent.toFixed(1)}%`}
                          </td>
                          <td className="px-3 py-2">
                            <input
                              aria-label={`Marks for ${row.full_name}`}
                              className="input num w-24"
                              type="number"
                              min="0"
                              max={selectedTest.max_marks}
                              step="0.1"
                              value={testMarks[row.student_id] ?? ""}
                              onChange={(event) =>
                                onChangeTestMark(row.student_id, event.target.value)
                              }
                            />
                          </td>
                          <td className="num px-3 py-2">
                            {row.percent == null ? "Pending" : `${row.percent.toFixed(1)}%`}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <button className="btn btn-primary w-full" disabled={busy}>
                  Save test results
                </button>
              </form>
            )
          ) : (
            <div className="overflow-x-auto rounded-xl border border-line bg-surface">
              <table className="w-full min-w-[22rem] border-collapse text-sm">
                <thead>
                  <tr className="border-b border-line text-left">
                    <th className="table-head px-3 py-2">Before</th>
                    <th className="table-head px-3 py-2">Your marks</th>
                    <th className="table-head px-3 py-2">After</th>
                    <th className="table-head px-3 py-2">Gap closed</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedTest.results.map((row) => (
                    <tr key={row.student_id} className="border-b border-line last:border-0">
                      <td className="num px-3 py-2">
                        {row.baseline_percent == null
                          ? "—"
                          : `${row.baseline_percent.toFixed(1)}%`}
                      </td>
                      <td className="num px-3 py-2">
                        {row.marks == null
                          ? "Not recorded"
                          : `${row.marks}/${selectedTest.max_marks}`}
                      </td>
                      <td className="num px-3 py-2">
                        {row.percent == null ? "Pending" : `${row.percent.toFixed(1)}%`}
                      </td>
                      <td className="px-3 py-2">
                        {row.gap_closed == null
                          ? "—"
                          : row.gap_closed
                            ? "Yes"
                            : "Not yet"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : null}
    </Drawer>
  );
}
