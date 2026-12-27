# AXIOM: quiz-first product flow

This combines the Claude Mermaid and written transcription with the useful
clarification in DeepSeek's notes: the topic explainer is its own student
capability, and the Ask AXIOM chat needs visible activity. The product theme is
AI-assisted learning, so the interface shows real work progress and evidence at
the point where work happens.

```mermaid
flowchart TD
  classDef mandatory fill:#fde8e8,stroke:#e03131,color:#7a1010
  classDef ai fill:#e7f0fb,stroke:#1971c2,color:#0b3a6b
  classDef normal fill:#f4f4f4,stroke:#444,color:#111
  classDef student fill:#fff1dc,stroke:#f08c00,color:#6b3d00
  classDef misc fill:#e6f5ea,stroke:#2f9e44,color:#14532d

  A["AXIOM: AI work is visible as real progress, sources, and results"]:::misc
  L["Login"]:::normal --> R{"Choose role / existing account"}:::normal
  R -->|Faculty first login| F1["Profile, profession, classroom, branch, year/semester, subject"]:::mandatory
  F1 --> F2["Upload CSV/XLSX roster: roll number, name, optional contact"]:::mandatory
  F2 --> F3["Classroom created; show room join code and roster"]:::normal
  R -->|Student sign up| S1["Enter classroom join code and claim own roll number"]:::student
  S1 --> S2["Link account to the matching roster row and classroom"]:::student
  F3 --> U["Upload syllabus, notes, units, topic notes, or marks; tag each file"]:::normal
  U --> P["Extract PDF text and pages; flag scanned/empty documents"]:::ai
  P --> C["Chunk, count tokens, embed, and store classroom-scoped vectors"]:::ai
  C --> T["Extract unit/topic checklist with source references"]:::ai
  T --> FC["Faculty reviews checklist and marks completed units/topics"]:::normal
  FC --> Q["Generate tagged quiz from selected completed topics"]:::ai
  Q --> QA["Validate question format, answer key, topic tags, and source"]:::ai
  QA --> AP["Faculty reviews and publishes quiz"]:::normal
  AP --> D["Deliver in app; email/SMS when configured"]:::ai
  D --> S3["Student takes quiz"]:::student
  S2 --> S3
  S3 --> E["Score by question and topic"]:::normal
  E --> M{"Faculty chooses evidence"}:::normal
  M -->|Quiz only| CR["Explainable critical-student assessment from quiz evidence"]:::ai
  M -->|Quiz plus uploaded marks| CR2["Combine quiz evidence and visible marks formula"]:::ai
  CR --> K{"Needs intervention?"}:::normal
  CR2 --> K
  K -->|No| REG["Encouraging dashboard; continue learning tools"]:::student
  K -->|Yes| W["Identify weak topics from incorrect/low-scoring answers"]:::ai
  W --> I["Link matching PDF pages and build easy-to-hard study plan"]:::ai
  W --> X["Explain a weak topic from the uploaded course material"]:::ai
  I --> MZ["AI mastery quiz; pass to mark topic complete"]:::ai
  X --> MZ
  I --> CHAT["Floating Ask AXIOM chat with source citations and activity animation"]:::ai
  REG --> CHAT
  MZ --> TR["Track attempts, completion, feedback, and plan changes"]:::normal
  CHAT --> TR
  TR --> FU["Faculty monitors follow-up and student progress"]:::normal
  FU --> I
```

## Written flow

1. **Sign in and choose a role.** Faculty who are setting up for the first time
   complete a required profile and classroom flow. A faculty member provides
   their name, email, password, profession, branch, year/semester, and subject.
2. **Create a classroom and load its roster.** Faculty import CSV or Excel with
   roll number and name; phone and email are optional notification fields. AXIOM
   shows the room's join code and its roster. Students sign up with that code,
   select their own roll number, and claim the matching roster entry. The server
   must prevent claiming a row already owned by another account.
3. **Upload and prepare course material.** Every file has at least one type flag
   such as syllabus, notes, unit notes, topic notes, or marks. For PDFs AXIOM
   extracts text and page numbers, chunks the text, counts tokens, creates
   embeddings, and stores vectors with classroom, subject, file type, unit/topic,
   and page metadata. The AI activity panel reports actual counts and any
   extraction/embedding fallback. Scanned PDFs are identified for OCR.
4. **Build a quiz.** AXIOM suggests unit and topic checkboxes from course
   material. Faculty confirms which topics are complete, selects the quiz scope,
   reviews the generated draft, then publishes it. Questions have a topic tag,
   answer key, and source reference. Students receive an in-app quiz; email or
   SMS delivery can be enabled when configured.
5. **Assess from evidence.** Students take the quiz and AXIOM scores each topic.
   Faculty can assess from the quiz alone or include imported mid-semester marks.
   AXIOM shows the inputs and calculation used. Students who need intervention
   receive an alert.
6. **Support and track learning.** A student who needs support sees weak topics,
   the matching faculty PDF pages, an easy-to-hard plan, a topic explainer, and a
   mastery quiz. Passing the mastery quiz marks that topic complete. All students
   can use Ask AXIOM from a floating button; answers use permitted course
   material and show citations. Progress, quiz attempts, feedback, and plan
   updates feed the faculty follow-up view.
7. **Show AI work clearly.** Progress animation shows actual stages such as
   extracting pages, indexing chunks, retrieving cited evidence, validating a
   quiz, or preparing a plan. It shows the selected model/fallback path and
   finished result. It does not expose or invent private model chain-of-thought.

## Model and retrieval choice

Use NVIDIA NIM `qwen/qwen4-35b-a3b` as the hosted generation default. The
fallback chain checks a configured compatible API, then discovers available
Ollama and LM Studio chat models at runtime. Use NVIDIA NIM
`nvidia/nemotron-3.5-embed-8b` for hosted embeddings, with local embedding
models discovered automatically and a deterministic offline fallback. RAG is
the default for chat and topic explanations. Quiz creation retrieves the
selected unit/topic chunks; a revision guide summarizes those chunks in bounded
sections. The model receives retrieved text and structured quiz evidence, never
the embedding vectors. If both providers fail, keep deterministic classroom
features available and report that AI generation could not complete.
