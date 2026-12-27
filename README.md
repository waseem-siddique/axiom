# AXIOM

### From syllabus to study plan — one connected classroom workspace.

AXIOM is a full-stack classroom management and academic intervention platform built for faculty and students. Faculty can register syllabi, organize course materials, generate AI-powered assessments, and monitor student performance. Students can join classrooms, access learning resources, attempt assessments, and follow personalized AI-assisted study plans.

The platform combines academic management, AI-powered learning, performance analytics, and intervention planning in a single workspace.

<p align="center">
  <img src="https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Frontend-React%2018-61DAFB?logo=react&logoColor=black" alt="React">
  <img src="https://img.shields.io/badge/Database-PostgreSQL%2016-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Node.js-18%2B-339933?logo=node.js&logoColor=white" alt="Node.js">
  <img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="MIT License">
</p>

---

## Table of Contents

- [Overview](#-overview)
- [Features](#-features)
- [Tech Stack](#-tech-stack)
- [Repository Structure](#-repository-structure)
- [Getting Started](#-getting-started)
  - [Prerequisites](#prerequisites)
  - [Option A: Native Windows Setup](#option-a-native-windows-setup)
  - [Option B: Docker Setup](#option-b-docker-setup)
- [Configuration and AI Providers](#-configuration-and-ai-providers)
- [Creating a Classroom](#-creating-a-classroom)
- [Testing](#-testing)
- [Documentation](#-documentation)
- [License](#-license)

---

## ✨ Overview

AXIOM provides a structured academic workflow connecting faculty, students, course materials, assessments, and performance monitoring.

The platform follows a syllabus-driven approach:

1. Faculty create classrooms and register course details.
2. Student rosters are imported and students claim their accounts.
3. Syllabi are processed into structured units and topics.
4. Learning materials are uploaded, extracted, and mapped to topics.
5. AI generates assessments using the registered course content.
6. Student performance is analyzed to identify learning gaps.
7. Personalized study plans and follow-up activities help students improve.

### Clean Workspace

AXIOM starts with a clean academic workspace.

- Academic catalogue preloaded with branches and R23 subjects.
- No predefined faculty or student accounts.
- No sample classrooms, rosters, marks, or notes.
- No demonstration data or unrelated test records.

See the [Product Flow](docs/) documentation for the complete workflow and system overview.

---

## 🚀 Features

| Feature | Description |
|---|---|
| 🎓 Faculty Onboarding | Faculty registration with profile, branch, semester (1–8), subject, and classroom creation. |
| 📥 Roster Management | Import student rosters through CSV/XLSX files with roll numbers, names, and optional contact information. |
| 🔐 Student Onboarding | Students claim their assigned roster entry using their roll number and create their own credentials. |
| 📖 Syllabus Management | Upload syllabi and generate a proposed five-unit topic outline. |
| 📚 Learning Materials | Upload notes and learning resources with document extraction, chunking, topic matching, and source references. |
| 🤖 AI Assessments | Generate topic-based quizzes and periodic tests with answer-key validation and citations. |
| 🔍 Search & Ask AXIOM | Classroom-scoped semantic search and AI chat grounded in uploaded course materials. |
| 📊 Performance Analysis | Identify academically critical students using quiz evidence, marks, and attendance data. |
| 🧭 Study Plans | Generate personalized weekly study plans, daily tasks, targets, and revision guides. |
| 🎯 Mastery Tracking | Support continuous improvement through mastery quizzes, feedback, and progress monitoring. |
| 🔔 Notifications & Reports | Provide follow-up notifications, student feedback, and academic reports. |
| 🔌 Flexible AI Providers | Support hosted and local AI providers with live availability checks and deterministic fallbacks. |

---

## 🛠 Tech Stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.11+, FastAPI |
| ORM & Migrations | SQLAlchemy 2, Alembic |
| Frontend | React 18, Vite 5, React Router 6 |
| Styling & Animation | Tailwind CSS, Motion |
| Database | PostgreSQL 16 |
| Authentication | PyJWT |
| AI Providers | NVIDIA NIM, OpenAI-compatible APIs, Ollama, LM Studio |
| Document Processing | PyMuPDF, pypdf |
| Tokenization | tiktoken |
| Numerical Processing | NumPy |
| Background Jobs | APScheduler |
| Packaging & Deployment | Docker Compose / Native Windows Scripts |
| Testing | Python unittest |

---

## 🗂 Repository Structure

```text
axiom/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes/          # FastAPI routes
│   │   ├── agents/              # AI agent runtime and tools
│   │   ├── core/                # Configuration, security, dependencies
│   │   ├── db/                  # Database session and setup
│   │   ├── models/              # SQLAlchemy models
│   │   ├── schemas/             # Pydantic schemas
│   │   ├── services/            # Business logic and AI services
│   │   └── storage/             # Local upload storage (git-ignored)
│   │
│   ├── alembic/                 # Database migrations
│   ├── scripts/                 # Backend maintenance scripts
│   ├── templates/               # Student roster templates
│   ├── tests/                   # Unit tests
│   ├── .env.example             # Backend environment template
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   │   ├── components/          # Shared UI components
│   │   ├── context/             # React context
│   │   ├── lib/                 # API client and helpers
│   │   └── pages/               # Faculty, student, admin pages
│   │
│   ├── .env.example
│   ├── package.json
│   └── Dockerfile
│
├── docs/                        # Product and technical documentation
│
├── scripts/
│   ├── dev.ps1                  # Native Windows launcher
│   └── start.ps1                # Docker launcher
│
├── docker-compose.yml
├── LICENSE
└── README.md
```

---

## ⚡ Getting Started

AXIOM supports two deployment options:

- **Native Windows:** Run the backend, frontend, and an isolated PostgreSQL cluster without Docker.
- **Docker:** Run the complete application using Docker Compose.

Choose either option depending on your development environment.

### Prerequisites

**Option A — Native Windows**

- Windows 10/11
- Python 3.11+
- Node.js 18+
- PostgreSQL installation with `initdb`, `pg_ctl`, and `psql` binaries available.

**Option B — Docker**

- Windows 10/11
- Docker Desktop
- Docker Compose

---

### Option A: Native Windows Setup

Run the following command from the project root using Windows PowerShell 5.1:

```powershell
.\scripts\dev.ps1
```

The launcher automatically:

1. Creates an isolated PostgreSQL cluster inside `backend\.pgdata`.
2. Runs PostgreSQL on `127.0.0.1:5434`.
3. Creates a Python virtual environment at `backend\.venv`.
4. Installs backend dependencies when required.
5. Installs frontend dependencies when `node_modules` is missing.
6. Applies Alembic database migrations.
7. Starts the FastAPI backend and React frontend.

**Application URLs**

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API | http://127.0.0.1:8000 |
| API Documentation | http://localhost:8000/docs |
| PostgreSQL | 127.0.0.1:5434 |

The Vite development proxy forwards `/api` requests to the backend, keeping the browser on a single origin.

#### Launcher Commands

```powershell
# Prepare environment and apply migrations
.\scripts\dev.ps1 -Mode Setup

# Check application status
.\scripts\dev.ps1 -Mode Status

# Stop application services
.\scripts\dev.ps1 -Mode Stop

# Restart application
.\scripts\dev.ps1 -Restart

# Start backend with automatic reload
.\scripts\dev.ps1 -Reload

# Use a different PostgreSQL port
.\scripts\dev.ps1 -Port 5435
```

#### Using an Existing PostgreSQL Database

You can connect AXIOM to an existing native PostgreSQL database instead of creating an isolated cluster.

```powershell
.\scripts\dev.ps1 -DatabaseUrl "postgresql+psycopg://user:password@127.0.0.1:5432/axiom_flow"
```

Alternatively, set the environment variable before running the launcher:

```powershell
$env:AXIOM_NATIVE_DATABASE_URL = "postgresql+psycopg://user:password@127.0.0.1:5432/axiom_flow"

.\scripts\dev.ps1
```

**Important Notes**

- The isolated native database runs on port `5434` by default.
- Existing Windows PostgreSQL services on port `5432` are not modified or accessed by the default launcher.
- Native PostgreSQL data is stored separately from Docker database volumes.
- Native and Docker environments do not share accounts, classrooms, or uploaded files.

---

### Option B: Docker Setup

Make sure Docker Desktop is running.

From the project root, execute:

```powershell
.\scripts\start.ps1
```

The launcher builds and starts:

- React frontend
- FastAPI backend
- PostgreSQL database

**Application URLs**

| Service | URL |
|---|---|
| Frontend | http://localhost:8080 |
| Backend API | http://localhost:8000 |
| API Documentation | http://localhost:8000/docs |
| PostgreSQL | 127.0.0.1:5433 |

#### Docker Launcher Commands

```powershell
# Check application status
.\scripts\start.ps1 -Mode Status

# View application logs
.\scripts\start.ps1 -Mode Logs

# Stop services while retaining data
.\scripts\start.ps1 -Mode Stop

# Reset the AXIOM demo environment
.\scripts\start.ps1 -Mode ResetDemo
```

#### ResetDemo Behaviour

The `ResetDemo` command:

- Removes only the two designated AXIOM Docker volumes.
- Clears the AXIOM database and uploaded files.
- Rebuilds a fresh, empty workspace.
- Verifies volume labels before deletion.
- Does not target an existing host PostgreSQL database.

**Important:** `Stop` retains existing data, whereas `ResetDemo` clears AXIOM's designated database and upload volumes.

#### Running Docker Compose Directly

You can also start the application without the launcher:

```powershell
docker compose up --build -d
```

---

## 🔧 Configuration and AI Providers

AXIOM does not require an AI API key to start.

To configure AI providers:

1. Navigate to the backend directory.
2. Copy `.env.example` to `.env`.
3. Configure the required environment variables.
4. Restart the backend.

Never commit `backend/.env` to version control.

### NVIDIA NIM (Default Hosted Provider)

To use NVIDIA's hosted AI models, configure:

```ini
NVIDIA_API_KEY=your-api-key
NVIDIA_MODEL=qwen/qwen4-35b-a3b
LLM_PROVIDER=auto
```

### Supported AI Providers

AXIOM supports the following providers:

| Provider | Description |
|---|---|
| NVIDIA NIM | Hosted AI inference |
| OpenAI-Compatible API | Supports compatible external model endpoints |
| Ollama | Locally hosted language models |
| LM Studio | Local model inference through an API server |

### Provider Fallback Order

When `LLM_PROVIDER=auto`, AXIOM checks providers for availability and follows this fallback order:

1. NVIDIA NIM
2. Generic OpenAI-compatible API (optional)
3. Ollama
4. LM Studio

Live provider checks and deterministic fallbacks help maintain application usability when AI services are unavailable.

### Generic OpenAI-Compatible API

To enable an additional hosted API provider, configure:

```ini
LLM_API_KEY=your-api-key
LLM_BASE_URL=your-api-base-url
LLM_MODEL=your-model-name
```

### Local AI Models

AXIOM supports locally hosted models through Ollama and LM Studio.

**Default local endpoints:**

| Provider | Endpoint |
|---|---|
| Ollama | http://localhost:11434 |
| LM Studio | http://localhost:1234 |

Start the respective model server and load a compatible chat model.

For semantic document search, an embedding model should also be available.

AXIOM discovers embedding models separately. If no embedding model is available, it uses a deterministic hashed TF-IDF fallback.

### Recommended Configuration for Limited-RAM Machines

For systems with limited memory, use a small quantized model.

Examples:

- `qwen2.5:3b` through Ollama
- `llama3.2:3b` through Ollama
- 1B–3B Q4 GGUF models through LM Studio

For embeddings, consider a compact model such as:

- `nomic-embed-text`

Configure the provider preference:

```ini
LLM_PROVIDER=local
```

Additional settings:

```ini
LOCAL_LLM_TIMEOUT_SECONDS=120
LOCAL_LLM_MAX_TOKENS=0
```

`LOCAL_LLM_TIMEOUT_SECONDS` allows slower local models additional processing time.

`LOCAL_LLM_MAX_TOKENS=0` leaves the completion token limit unchanged.

When running through Docker, local AI services are accessed using `host.docker.internal` rather than `localhost`.

### Default NVIDIA Models

| Purpose | Model |
|---|---|
| Chat | Qwen4 35B A3B |
| Embeddings | NVIDIA Nemotron 3.5 Embed 8B |

NVIDIA's hosted endpoints, model availability, and free-tier limits may change. Check the live NVIDIA model catalogue before a demonstration.

For more details, see the model providers documentation.

---

## 🏫 Creating a Classroom

Follow these steps to configure a new classroom in AXIOM.

### 1. Faculty Registration

- Open the AXIOM login page.
- Create a faculty account.
- Complete the faculty profile.

### 2. Classroom Creation

Select the required:

- Branch
- Semester (1–8)
- Subject

AXIOM generates a classroom join code that can be shared with students.

### 3. Upload Student Roster

Upload a student roster using either of the provided workbooks:

| File | Description |
|---|---|
| `backend/templates/4CSEA_Student_Roster_2026-27.xlsx` | Converted 4CSEA student roster |
| `backend/templates/60_student_roster_template.xlsx` | Blank roster template |

Supported upload formats:

- CSV
- XLSX

The roster can include:

- Roll number
- Student name
- Phone number (optional)
- Email address (optional)

### 4. Student Onboarding

- Share the classroom join code.
- Students enter their roll number.
- Students claim their corresponding roster entry.
- Students create their login credentials.

### 5. Register the Syllabus

Upload the course syllabus.

AXIOM processes the syllabus and proposes a structured five-unit topic outline for faculty review.

### 6. Upload Learning Materials

After registering the topic outline, upload course notes and other learning materials.

AXIOM extracts and processes the documents, then matches their content to the registered topics.

**Note:** The provided roster workbooks are only upload templates. They do not automatically create student accounts or classrooms.

---

## 🧪 Testing

AXIOM includes a backend unit test suite and a fresh database verification script.

Run the commands from the backend directory.

### Run Unit Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

### Verify Fresh Database Setup

After starting AXIOM with a fresh database, execute:

```powershell
.\.venv\Scripts\python.exe scripts\fresh_database_test.py
```

This verifies that the database migrations and clean workspace are ready.

---

## 📖 Documentation

Additional technical and product documentation is available in the `docs/` directory.

| Documentation | Description |
|---|---|
| Product Flow | End-to-end workflow diagram and explanation |
| Model Providers | AI provider configuration and local model guidance |
| Product Decisions | Key architectural and product design decisions |
| Accounts & Clean Workspace | Account model and empty-workspace behaviour |
| Academic Catalogue | Branches and R23 subject catalogue |
| Data Model & Schema Map | Database schema overview |
| Assessment & Marks Model | Quizzes, periodic tests, and marks |
| Performance Analysis | Critical-student detection logic |
| Intervention Planning Engine | Study plan generation and intervention logic |
| Targets & Study Plans | Goals, tasks, and revision guides |
| Notes, Periodic Tests, Reports & Follow-up | Modules 9–10 reference |
| R23 Course Data | Academic course data reference |
| Demo Script | Step-by-step demonstration walkthrough |
| Design References | UI/UX design references |

---

## 📄 License

AXIOM is licensed under the **MIT License**.

See the [LICENSE](LICENSE) file for the complete license text.

```text
MIT License

Copyright (c) 2026 AXIOM Contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
```

---

<p align="center">
  <strong>Built for faculty and students — from syllabus to study plan.</strong>
</p>
