# AXIOM product decisions

**Status:** working decisions for the quiz first AXIOM redesign. The handwritten
flow and Claude's transcription are the product source of truth; DeepSeek's
notes add the clarified topic explainer and implementation details where they
fit that flow.

## Product shape

- Adapt the current application and retain its useful foundation: authentication,
  classroom scoping, roster import, RAG storage, agent runtime, reports, and the
  visual design system.
- Make the learning loop quiz first: faculty setup and roster -> tagged course
  materials -> AI topic checklist -> faculty confirmation -> AI quiz -> student
  attempt -> evidence based critical-student decision -> topic intervention and
  mastery -> faculty follow-up.
- Keep legacy academic tools available during migration, but make the sidebar
  expose only the core workflow. Fold secondary actions into their relevant
  classroom or workflow screens as those screens are rebuilt.
- A student claims their roster row using the classroom join code and their own
  roll number. The system links that student to the right classroom enrollment;
  classroom join codes identify rooms, and are not individual student codes.

## AI and course documents

- No AXIOM-owned transformer. Use one provider interface for an OpenAI-compatible
  API model and Ollama. Configure either as primary and the other as fallback;
  preserve deterministic behavior if both are unavailable.
- Use RAG for chat and topic explanations. For quizzes, retrieve chunks for the
  faculty-selected units/topics. For a revision PDF, summarize the selected
  course material in bounded chunks and combine the summaries.
- Never send embedding vectors to a language model. The application embeds the
  question, retrieves relevant chunks, then sends the retrieved text and
  structured evidence to the configured model.
- Ingest faculty PDFs as text extraction -> chunking/token counting -> embedding
  -> database storage. Preserve document flag, classroom, subject, unit/topic,
  and page metadata for retrieval and citations. Report scanned PDFs that need
  OCR instead of silently treating them as indexed.
- Keep critical-student decisions explainable and tied to quiz evidence, with an
  optional faculty-selected marks input. AI can explain evidence and recommend
  interventions; it does not silently change a student's classification.
- AI activity UI must be backed by real ingestion/job/agent events and identify
  the active model path. Do not present private chain-of-thought. Show concise
  progress actions, evidence used, validation, fallback reason, and result.

## UI and account controls

- Keep the existing editorial visual language and responsive shell.
- Keep primary navigation short and task-oriented. The account menu in the
  upper-right holds Profile, Settings, password change, theme, and sign out.
- Put the AXIOM brand and sidebar collapse control together at the bottom of the
  desktop sidebar.
- Show Ask AXIOM as a floating assistant on signed-in student pages. It uses
  classroom/course evidence and exposes a visible activity timeline while it
  works.

## Rollout order

1. Record the product flow and decisions (this document and
   [axiom-product-flow.md](axiom-product-flow.md)).
2. Simplify navigation and establish shared AI activity presentation.
3. Establish clean onboarding. Faculty signup, classroom roster upload, and
   student roster claims are in place; document flags and delivery details remain.
4. Keep PDF text extraction, chunking, token counts, embeddings, and database
   storage; add OCR detection and stage-level ingestion events.
5. Build topic extraction/confirmation, quiz creation/review/delivery, attempts,
   and per-topic results.
6. Build critical-student intervention, mastery quizzes, adaptive plans, and
   faculty monitoring around that evidence.
7. Add provider health/failover controls and delivery integrations.

## Model defaults

- Hosted generation: NVIDIA NIM `qwen/qwen4-35b-a3b` by default, with generic
  OpenAI-compatible APIs, Ollama, and LM Studio in the checked fallback chain.
- Local chat and embedding model IDs are discovered from their running servers;
  AXIOM does not pin an Ollama or LM Studio model name.
- NVIDIA NIM `nvidia/nemotron-3.5-embed-8b` is the default hosted embedding
  route. If no embedding provider is reachable, deterministic hashed TF-IDF
  vectors preserve offline operation.
- Provider IDs and endpoints remain configurable. Documents should be
  reindexed after changing embedding providers so stored vectors share one space.
- Keep classification quiz only by default; allow marks as an explicit faculty
  option and show the formula/evidence used.
- Keep student questions auto-gradable (for example, multiple choice) for the
  first quiz release so topic mastery scores are reproducible.
