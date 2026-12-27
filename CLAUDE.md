# CLAUDE.md — AXIOM Project Context

## 1. Project Overview

**Project Name:** AXIOM  
**Institution:** Kamala Institute of Technology & Science (KITS), Singapur  
**Academic Year:** 2026–2027  
**Project Type:** B.Tech CSE Major Project

**AXIOM (AI-Powered Academic Intervention Planning & Student Success Platform)** is a web-based academic platform designed to identify students who are academically struggling, detect weak subjects, analyse their performance, and generate personalized study plans to improve academic outcomes.

### Core Objective
AXIOM identifies slipping subjects while sufficient time remains in the semester to improve performance. It connects faculty, students, academic records, syllabus information, assessments, and AI-assisted intervention planning in one platform.

**Core philosophy:** Academic intervention should be proactive, explainable, measurable, and actionable.

## 2. Technology Stack

Use the existing implementation as the source of truth.

| Component | Technology |
|---|---|
| Frontend | React 18 |
| Backend | Python FastAPI |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy |
| Authentication | JWT + refresh tokens |
| Session handling | HTTP-only cookies |

Do not replace existing technologies or introduce a new framework without a strong technical reason.

Inspect the actual repository before assuming additional libraries, services, or configurations.

## 3. Main User Roles

### Faculty
Faculty members can:
- Register and authenticate.
- Create classrooms.
- Configure subjects, academic terms, and sections.
- Generate classroom join codes.
- Enroll and manage students.
- Upload and process syllabus information.
- Share learning materials.
- Generate AI-powered assessments.
- Review student performance.
- Identify academically struggling students.
- Monitor student progress and intervention plans.

### Students
Students can:
- Join classrooms using a join code and roll number.
- Access their enrolled classrooms.
- View subjects and syllabus information.
- Access learning materials.
- Attempt assessments.
- View assessment results and academic performance.
- Identify weak subjects.
- Access personalized study plans.
- Track their academic progress.

Verify each feature against the actual implementation before modifying it.

## 4. Core Modules

The application is organized around these functional areas:

1. Authentication and role management.
2. Faculty and student management.
3. Classroom creation and enrollment.
4. R23 syllabus management and processing.
5. Learning materials management.
6. AI assessment generation.
7. Assessment submission and evaluation.
8. Academic performance analysis.
9. Student risk identification.
10. Personalized study planning.
11. Faculty and student dashboards.

Maintain consistency between frontend, backend, database, and actual user workflows.

## 5. Academic Data and R23 Context

AXIOM uses the KITS/JNTUH R23 academic curriculum.

Known project-level data:
- 8 B.Tech branches in the R23 catalogue.
- 346 syllabus units containing actual syllabus text.
- 27 faculty accounts.
- 6 assessment schemes covering CIE and SEE across course types.

These are project context figures, not guaranteed live database counts. Verify before presenting them as current operational statistics.

Academic calculations and performance analysis must be based on the applicable assessment scheme and actual available academic records.

Never invent marks, attendance, student performance, or academic risk scores.

## 6. Important Architecture and Workflow Rules

- Maintain separate faculty and student permissions.
- Use proper backend authorization, not just frontend route protection.
- Students must belong to the correct classroom and academic context.
- Validate join codes and roll numbers before enrollment.
- Prevent unauthorized access to another student's academic records.
- Ensure syllabus and assessment data remain associated with the correct subject and classroom.
- Keep academic calculations consistent across dashboards and reports.
- Handle missing or insufficient performance data explicitly.
- AI-generated recommendations must be grounded in available syllabus and performance data.
- Study plans should be actionable, subject-specific, and academically relevant.

## 7. UI/UX Design Principles

AXIOM should look and feel like a professional academic SaaS product.

Always prioritize:
- Clean, modern, minimal interfaces.
- Clear information hierarchy.
- Consistent typography, spacing, colors, and components.
- Responsive desktop, tablet, and mobile layouts.
- Intuitive navigation.
- Useful empty, loading, success, and error states.
- Accessible forms and readable dashboards.
- Consistent light/dark/system theme behavior, where supported.

Avoid:
- Unnecessary animations.
- Excessive gradients and decorative elements.
- Cluttered dashboards.
- Inconsistent component styling.
- Fake statistics or placeholder functionality.
- Decorative UI that compromises usability.

Improve existing designs incrementally rather than redesigning everything unnecessarily.

## 8. Development Rules

Whenever working on AXIOM:

1. Inspect relevant existing files before modifying them.
2. Understand existing implementation and dependencies.
3. Follow established project architecture and coding conventions.
4. Reuse existing components, utilities, and services.
5. Fix root causes rather than applying temporary workarounds.
6. Keep frontend/backend contracts consistent.
7. Validate all inputs on the backend.
8. Preserve existing working functionality.
9. Avoid duplicate APIs, components, and database models.
10. Do not hardcode data to simulate completed functionality.
11. Avoid unnecessary dependencies and architectural complexity.
12. Never expose secrets, API keys, passwords, or tokens.

## 9. Database and Security

- Preserve existing database relationships and integrity.
- Use appropriate SQLAlchemy patterns.
- Avoid destructive database operations.
- Do not delete or reset existing data without explicit authorization.
- Use secure password handling.
- Protect refresh tokens and session cookies.
- Enforce role-based authorization.
- Validate file uploads and user inputs.
- Avoid exposing sensitive academic information.
- Never commit environment secrets.

Database migrations must be handled carefully and consistently with the existing setup.

## 10. Testing and Verification

After significant modifications:
- Run the relevant backend and frontend checks.
- Test API integrations.
- Verify authentication and authorization.
- Check database operations.
- Test critical faculty and student workflows.
- Verify responsive layouts.
- Run available tests and production builds.
- Fix regressions introduced by changes.

Never claim a feature works without verifying it.

## 11. Working Style for Claude Code

Work as an autonomous senior engineer.

- Make practical improvements directly in the codebase.
- Prioritize correctness, reliability, security, and usability.
- Do not spend excessive tokens explaining obvious observations.
- Avoid repeatedly analysing the entire repository.
- Read only relevant files when working on a specific task.
- Do not generate lengthy plans when implementation is requested.
- Do not ask for approval for routine, safe changes.
- Ask before destructive or irreversible operations.
- Clearly report genuine limitations and unverified functionality.

## 12. Non-Negotiable Rules

1. AXIOM is an academic intervention platform, not a generic student management system.
2. Preserve the existing technology stack and working architecture.
3. Academic calculations must be accurate and explainable.
4. AI recommendations must use actual available academic data.
5. Never fabricate functionality, data, test results, or implementation claims.
6. Maintain faculty/student data isolation.
7. Prioritize real functionality over cosmetic changes.
8. Keep the application maintainable and suitable for academic demonstration.

---

**Overall Goal:** Continuously improve AXIOM into a reliable, intelligent, secure, and polished academic intervention platform while preserving its original purpose, existing implementation, and academic correctness.
