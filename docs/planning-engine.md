# Module 6 - the intervention planning engine

`backend/app/services/planner.py` writes the plan a mentor hands to a student:
an explanation, a ranked set of subjects, a syllabus unit to start at, and
actions for the week. Two engines produce that shape.

## The two engines

| Engine | When | What it costs |
| --- | --- | --- |
| Rules (`axiom-rules-v1`) | Default, and the fallback | Nothing. Deterministic, offline, no key |
| Language model | When a provider is configured and `PLAN_ENGINE` is `auto` or `llm` | One OpenAI-compatible API or Ollama call per plan, with provider failover |

Both are given the same evidence, and both write into the same tables. The
plan row records `model_name`, so a plan written by a model is never mistaken
for one written by the rules.

## What the rules engine does

1. Takes the subjects the analysis flagged (risk at or above 35), worst first,
   at most three. A student who is flagged but has no subject above 35 gets the
   single weakest subject, so the plan never contradicts the attention level.
2. Attaches a syllabus unit: the last unit when the semester end paper is the
   weak part, otherwise the first unit after the opening one. AXIOM does not
   track how far the class has reached unit by unit, so this is a stated
   heuristic, not a measurement.
3. Writes actions straight from the signals, with the numbers in them:
   * attendance short by 12 classes or fewer - attend the next N classes;
   * attendance short by more - take the register to the mentor (attending
     alone cannot fix it);
   * semester end paper under the requirement - two previous-year papers;
   * failing but the paper is not the problem - take the answer scripts to the
     faculty;
   * a falling mid-term trend - redo Mid 2 under exam timing;
   * missing marks - ask the faculty to enter them;
   * always - study the chosen unit in three 40-minute sessions.
4. Writes the explanation from the same signals, in two to four sentences, so
   the prose and the priority list can never disagree.

## What the model engine does

The request sends one JSON object: the student's analysed subjects with their
numbers, signals, missing components and unit titles, plus the target, the
term, and the list of subject codes it is allowed to name.

The reply must be a JSON object with `explanation`, `confidence` and
`priorities`. Before anything is stored it is checked:

* the explanation is 40 to 1400 characters;
* confidence is a number between 0 and 1;
* there are at most three priorities;
* every `subject_code` is one the evidence actually contains, and no subject is
  repeated;
* every priority has a reason of 10 to 600 characters and one to four actions of
  5 to 240 characters;
* a topic, if given, is a title, not a paragraph.

Any failure - no key, timeout, HTTP error, malformed JSON, an invented subject -
falls back to the rules engine and the reason is shown on the plan screen. The
evidence summary is always written from the database, never by the model.

## Versions

Generating again does not overwrite anything:

* `intervention_plans.version` goes up by one, `parent_plan_id` points at the
  previous version, and the previous row moves to `REVISED`;
* a `plan_revisions` row records the trigger, the engine and the attention level
  at that moment;
* the plan screen lists earlier versions under the current one.

## Configuration

```ini
# backend/.env
PLAN_ENGINE=auto          # auto | rules | llm
LLM_API_KEY=              # optional generic OpenAI-compatible fallback
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=                # model ID for the optional generic API fallback
LLM_PROVIDER=auto         # auto | nvidia | api | ollama | lmstudio
NVIDIA_API_KEY=            # primary hosted provider
NVIDIA_MODEL=qwen/qwen4-35b-a3b
OLLAMA_BASE_URL=http://localhost:11434/v1
LM_STUDIO_BASE_URL=http://localhost:1234/v1
LLM_TIMEOUT_SECONDS=30
LLM_MAX_TOKENS=1200
```

Any OpenAI-compatible endpoint works: change `LLM_BASE_URL` to another hosted
provider and set its key and model. For local Ollama and LM Studio, AXIOM finds
available model IDs without an `OLLAMA_MODEL` setting. `GET /api/analysis/engine` reports which
engine is live, and `/api/health` shows it too, so a demo never claims a model
that is not configured.

## Checking the model path without a paid key

`tools/llm_stub.py` is a small server that answers in the OpenAI response shape.
Run it, point `LLM_BASE_URL` at it, and the planner exercises the real request,
validation and storage path:

```bash
python tools/llm_stub.py &                 # answers on 127.0.0.1:8899
LLM_API_KEY=stub LLM_BASE_URL=http://127.0.0.1:8899/v1 uvicorn app.main:app
```

Switch the stub's `STUB_MODE` to `invalid` to see a reply that names a subject
which is not in the evidence: it is rejected and the rules engine takes over.

## API

| Method | Path | Who |
| --- | --- | --- |
| GET | `/api/student/plan` | student, the latest plan written for them |
| GET | `/api/faculty/students/{id}/plan` | faculty |
| POST | `/api/faculty/students/{id}/plan` | faculty, body `{"use_llm": true/false/null}` |
| GET | `/api/analysis/engine` | faculty |
