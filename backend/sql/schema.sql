--
-- PostgreSQL database dump
--

-- Dumped from database version 16.2
-- Dumped by pg_dump version 16.2

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: public; Type: SCHEMA; Schema: -; Owner: -
--

-- *not* creating schema, since initdb creates it


--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA public IS '';


--
-- Name: aggregation_rule; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.aggregation_rule AS ENUM (
    'SUM',
    'AVERAGE'
);


--
-- Name: assessment_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.assessment_type AS ENUM (
    'INTERNAL',
    'MID_TERM',
    'SEMESTER_END',
    'LAB',
    'OTHER',
    'MID_1',
    'MID_2',
    'ASSIGNMENT',
    'VIVA',
    'QUIZ',
    'END_SEMESTER',
    'LAB_WRITEUP',
    'LAB_VIVA',
    'LAB_INTERNAL_EXAM',
    'LAB_REPORT',
    'LAB_EXTERNAL_EXAM',
    'DRAWING_DAY_TO_DAY',
    'PROJECT_GUIDE',
    'PROJECT_REVIEW',
    'PROJECT_EXTERNAL'
);


--
-- Name: attention_level; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.attention_level AS ENUM (
    'OK',
    'WATCH',
    'CRITICAL'
);


--
-- Name: component_category; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.component_category AS ENUM (
    'CIE',
    'SEE'
);


--
-- Name: course_category; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.course_category AS ENUM (
    'BS',
    'ES',
    'PC',
    'HS',
    'MC',
    'PE',
    'OE'
);


--
-- Name: course_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.course_type AS ENUM (
    'THEORY',
    'LAB',
    'DRAWING',
    'PROJECT',
    'INTERNAL',
    'MANDATORY'
);


--
-- Name: coverage_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.coverage_status AS ENUM (
    'NOT_STARTED',
    'PARTIAL',
    'COVERED'
);


--
-- Name: import_kind; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.import_kind AS ENUM (
    'MARKS',
    'ATTENDANCE'
);


--
-- Name: import_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.import_status AS ENUM (
    'PENDING',
    'VALIDATED',
    'PARTIAL',
    'FAILED'
);


--
-- Name: issue_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.issue_type AS ENUM (
    'MISSING',
    'DUPLICATE',
    'STALE',
    'INVALID',
    'UNKNOWN_STUDENT',
    'UNKNOWN_SUBJECT',
    'OUT_OF_RANGE',
    'UNKNOWN_COMPONENT'
);


--
-- Name: notification_event; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.notification_event AS ENUM (
    'REPORT',
    'TASK',
    'REMINDER',
    'FOLLOW_UP'
);


--
-- Name: performance_band; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.performance_band AS ENUM (
    'STRONG',
    'AVERAGE',
    'WEAK'
);


--
-- Name: performance_trend; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.performance_trend AS ENUM (
    'IMPROVING',
    'STABLE',
    'DECLINING'
);


--
-- Name: plan_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.plan_status AS ENUM (
    'DRAFT',
    'SHARED',
    'ACTIVE',
    'REVISED',
    'CLOSED'
);


--
-- Name: quality_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.quality_status AS ENUM (
    'VALID',
    'WARNING',
    'REJECTED'
);


--
-- Name: report_type; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.report_type AS ENUM (
    'INDIVIDUAL',
    'GROUP',
    'PROGRESS',
    'DATA_QUALITY'
);


--
-- Name: resource_scope; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.resource_scope AS ENUM (
    'ALL',
    'STUDENT',
    'FACULTY'
);


--
-- Name: revision_trigger; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.revision_trigger AS ENUM (
    'FEEDBACK',
    'PERFORMANCE',
    'DATA_QUALITY',
    'MANUAL'
);


--
-- Name: study_plan_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.study_plan_status AS ENUM (
    'DRAFT',
    'ACTIVE',
    'ARCHIVED'
);


--
-- Name: task_difficulty; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.task_difficulty AS ENUM (
    'EASY',
    'MODERATE',
    'DIFFICULT'
);


--
-- Name: task_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.task_status AS ENUM (
    'PENDING',
    'DONE',
    'MISSED',
    'RECOVERED'
);


--
-- Name: topic_kind; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.topic_kind AS ENUM (
    'UNIT',
    'EXPERIMENT'
);


--
-- Name: user_role; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.user_role AS ENUM (
    'STUDENT',
    'FACULTY'
);


--
-- Name: user_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.user_status AS ENUM (
    'ACTIVE',
    'SUSPENDED',
    'PENDING'
);


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: academic_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.academic_records (
    student_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    term character varying(60) NOT NULL,
    assessment_type public.assessment_type NOT NULL,
    marks numeric(6,2),
    max_marks numeric(6,2),
    attendance_percent numeric(5,2),
    source_file_id uuid,
    captured_at timestamp with time zone DEFAULT now() NOT NULL,
    quality_status public.quality_status NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_record_attendance_range CHECK (((attendance_percent IS NULL) OR ((attendance_percent >= (0)::numeric) AND (attendance_percent <= (100)::numeric)))),
    CONSTRAINT ck_record_marks_max CHECK (((marks IS NULL) OR (max_marks IS NULL) OR (marks <= max_marks))),
    CONSTRAINT ck_record_marks_non_negative CHECK (((marks IS NULL) OR (marks >= (0)::numeric)))
);


--
-- Name: academic_reports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.academic_reports (
    student_id uuid,
    generated_by uuid NOT NULL,
    report_type public.report_type NOT NULL,
    term character varying(60),
    summary text NOT NULL,
    recommendations text,
    payload jsonb NOT NULL,
    generated_at timestamp with time zone NOT NULL,
    shared_at timestamp with time zone,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: academic_terms; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.academic_terms (
    name character varying(60) NOT NULL,
    academic_year character varying(12) NOT NULL,
    semester_number smallint NOT NULL,
    starts_on date,
    ends_on date,
    is_current boolean NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: assessment_components; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.assessment_components (
    scheme_id uuid NOT NULL,
    code character varying(32) NOT NULL,
    name character varying(80) NOT NULL,
    assessment_type public.assessment_type NOT NULL,
    category public.component_category NOT NULL,
    max_marks numeric(6,2) NOT NULL,
    weight numeric(6,2) NOT NULL,
    aggregation_group character varying(24),
    aggregation public.aggregation_rule NOT NULL,
    display_order integer NOT NULL,
    id uuid NOT NULL,
    CONSTRAINT ck_component_max_marks CHECK ((max_marks > (0)::numeric)),
    CONSTRAINT ck_component_weight CHECK ((weight >= (0)::numeric))
);


--
-- Name: assessment_schemes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.assessment_schemes (
    regulation character varying(8) NOT NULL,
    course_type public.course_type NOT NULL,
    name character varying(80) NOT NULL,
    description text,
    cie_max numeric(6,2) NOT NULL,
    see_max numeric(6,2) NOT NULL,
    min_cie_percent numeric(5,2) NOT NULL,
    min_see_percent numeric(5,2) NOT NULL,
    min_total_percent numeric(5,2) NOT NULL,
    is_active boolean NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_scheme_maxima CHECK (((cie_max >= (0)::numeric) AND (see_max >= (0)::numeric)))
);


--
-- Name: attendance_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.attendance_records (
    student_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    term character varying(60) NOT NULL,
    conducted_classes integer NOT NULL,
    attended_classes integer NOT NULL,
    source_file_id uuid,
    captured_at timestamp with time zone DEFAULT now() NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_attendance_attended CHECK ((attended_classes >= 0)),
    CONSTRAINT ck_attendance_attended_within_conducted CHECK ((attended_classes <= conducted_classes)),
    CONSTRAINT ck_attendance_conducted CHECK ((conducted_classes >= 0))
);


--
-- Name: audit_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_log (
    actor_id uuid,
    action character varying(80) NOT NULL,
    entity_type character varying(60) NOT NULL,
    entity_id uuid,
    meta jsonb NOT NULL,
    created_at timestamp with time zone NOT NULL,
    id uuid NOT NULL
);


--
-- Name: auth_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_sessions (
    user_id uuid NOT NULL,
    token_hash character varying(64) NOT NULL,
    issued_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone,
    user_agent character varying(255),
    ip_address character varying(64),
    id uuid NOT NULL
);


--
-- Name: data_quality_issues; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.data_quality_issues (
    record_id uuid,
    issue_type public.issue_type NOT NULL,
    issue_detail text NOT NULL,
    detected_at timestamp with time zone NOT NULL,
    resolved_at timestamp with time zone,
    resolved_by uuid,
    id uuid NOT NULL
);


--
-- Name: departments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.departments (
    code character varying(16) NOT NULL,
    name character varying(120) NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: faculty_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.faculty_profiles (
    user_id uuid NOT NULL,
    employee_code character varying(24) NOT NULL,
    department_id uuid NOT NULL,
    designation character varying(80),
    permission_scope jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: feedback; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.feedback (
    plan_id uuid,
    report_id uuid,
    submitted_by uuid NOT NULL,
    rating integer NOT NULL,
    comment text,
    created_at timestamp with time zone NOT NULL,
    id uuid NOT NULL,
    CONSTRAINT ck_feedback_rating CHECK (((rating >= 1) AND (rating <= 5)))
);


--
-- Name: follow_up_notes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.follow_up_notes (
    student_id uuid NOT NULL,
    faculty_id uuid NOT NULL,
    report_id uuid,
    note text NOT NULL,
    next_review_on date,
    created_at timestamp with time zone NOT NULL,
    id uuid NOT NULL
);


--
-- Name: import_batches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.import_batches (
    uploaded_by uuid NOT NULL,
    original_filename character varying(255) NOT NULL,
    file_type character varying(12) NOT NULL,
    kind public.import_kind NOT NULL,
    term character varying(60),
    status public.import_status NOT NULL,
    column_mapping jsonb NOT NULL,
    total_rows integer NOT NULL,
    valid_rows integer NOT NULL,
    warning_rows integer NOT NULL,
    rejected_rows integer NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    completed_at timestamp with time zone,
    id uuid NOT NULL
);


--
-- Name: import_issues; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.import_issues (
    batch_id uuid NOT NULL,
    row_number integer NOT NULL,
    issue_type public.issue_type NOT NULL,
    issue_detail text NOT NULL,
    raw_row jsonb NOT NULL,
    id uuid NOT NULL
);


--
-- Name: intervention_plans; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.intervention_plans (
    student_id uuid NOT NULL,
    created_by uuid,
    target_id uuid,
    term character varying(60) NOT NULL,
    version integer NOT NULL,
    status public.plan_status NOT NULL,
    evidence_summary text NOT NULL,
    explanation text NOT NULL,
    confidence numeric(4,3),
    model_name character varying(80),
    generated_at timestamp with time zone NOT NULL,
    parent_plan_id uuid,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_plan_confidence CHECK (((confidence IS NULL) OR ((confidence >= (0)::numeric) AND (confidence <= (1)::numeric)))),
    CONSTRAINT ck_plan_version CHECK ((version >= 1))
);


--
-- Name: notifications; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notifications (
    recipient_id uuid NOT NULL,
    event_type public.notification_event NOT NULL,
    title character varying(160) NOT NULL,
    body text,
    report_id uuid,
    task_id uuid,
    created_at timestamp with time zone NOT NULL,
    read_at timestamp with time zone,
    id uuid NOT NULL
);


--
-- Name: performance_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.performance_snapshots (
    student_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    term character varying(60) NOT NULL,
    marks_percent numeric(5,2),
    attendance_percent numeric(5,2),
    trend public.performance_trend NOT NULL,
    band public.performance_band NOT NULL,
    reasons jsonb NOT NULL,
    computed_at timestamp with time zone NOT NULL,
    id uuid NOT NULL,
    CONSTRAINT ck_snapshot_attendance_range CHECK (((attendance_percent IS NULL) OR ((attendance_percent >= (0)::numeric) AND (attendance_percent <= (100)::numeric)))),
    CONSTRAINT ck_snapshot_marks_range CHECK (((marks_percent IS NULL) OR ((marks_percent >= (0)::numeric) AND (marks_percent <= (100)::numeric))))
);


--
-- Name: plan_priorities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.plan_priorities (
    plan_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    topic_id uuid,
    priority_rank integer NOT NULL,
    reason text NOT NULL,
    recommended_actions jsonb NOT NULL,
    id uuid NOT NULL,
    CONSTRAINT ck_priority_rank CHECK ((priority_rank >= 1))
);


--
-- Name: plan_revisions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.plan_revisions (
    plan_id uuid NOT NULL,
    trigger public.revision_trigger NOT NULL,
    summary text NOT NULL,
    created_by uuid,
    created_at timestamp with time zone NOT NULL,
    id uuid NOT NULL
);


--
-- Name: programmes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.programmes (
    code character varying(24) NOT NULL,
    name character varying(120) NOT NULL,
    department_id uuid NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: report_shares; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.report_shares (
    report_id uuid NOT NULL,
    shared_with_id uuid NOT NULL,
    shared_at timestamp with time zone NOT NULL,
    viewed_at timestamp with time zone,
    id uuid NOT NULL
);


--
-- Name: student_attention; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.student_attention (
    student_id uuid NOT NULL,
    term character varying(60) NOT NULL,
    level public.attention_level NOT NULL,
    score numeric(5,2) NOT NULL,
    reasons jsonb NOT NULL,
    computed_at timestamp with time zone NOT NULL,
    id uuid NOT NULL,
    CONSTRAINT ck_attention_score CHECK (((score >= (0)::numeric) AND (score <= (100)::numeric)))
);


--
-- Name: student_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.student_profiles (
    user_id uuid NOT NULL,
    roll_number character varying(24) NOT NULL,
    programme_id uuid NOT NULL,
    semester smallint NOT NULL,
    batch_year smallint,
    phone character varying(20),
    mentor_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: student_targets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.student_targets (
    student_id uuid NOT NULL,
    term character varying(60) NOT NULL,
    target_percentage numeric(5,2) NOT NULL,
    target_gpa numeric(3,2),
    note text,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_target_percentage CHECK (((target_percentage >= (0)::numeric) AND (target_percentage <= (100)::numeric)))
);


--
-- Name: study_plan_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.study_plan_items (
    study_plan_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    topic_id uuid,
    day_of_week smallint NOT NULL,
    planned_minutes integer NOT NULL,
    focus_note text,
    id uuid NOT NULL,
    CONSTRAINT ck_item_day CHECK (((day_of_week >= 0) AND (day_of_week <= 6))),
    CONSTRAINT ck_item_minutes CHECK ((planned_minutes > 0))
);


--
-- Name: study_plans; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.study_plans (
    plan_id uuid NOT NULL,
    student_id uuid NOT NULL,
    week_start date NOT NULL,
    week_end date NOT NULL,
    revision_no integer NOT NULL,
    status public.study_plan_status NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_study_plan_revision CHECK ((revision_no >= 1)),
    CONSTRAINT ck_study_plan_week CHECK ((week_end >= week_start))
);


--
-- Name: study_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.study_tasks (
    plan_id uuid NOT NULL,
    study_plan_item_id uuid,
    student_id uuid NOT NULL,
    subject_id uuid NOT NULL,
    topic_id uuid,
    task_date date NOT NULL,
    activity text NOT NULL,
    estimated_minutes integer NOT NULL,
    status public.task_status NOT NULL,
    difficulty public.task_difficulty,
    check_in_note text,
    completed_at timestamp with time zone,
    rescheduled_from_date date,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_task_minutes CHECK (((estimated_minutes > 0) AND (estimated_minutes <= 600)))
);


--
-- Name: subjects; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.subjects (
    programme_id uuid NOT NULL,
    subject_code character varying(24) NOT NULL,
    subject_name character varying(160) NOT NULL,
    semester smallint NOT NULL,
    year_of_study smallint NOT NULL,
    credits numeric(4,2),
    lecture_hours smallint NOT NULL,
    tutorial_hours smallint NOT NULL,
    practical_hours smallint NOT NULL,
    course_type public.course_type NOT NULL,
    course_category public.course_category NOT NULL,
    regulation character varying(8) NOT NULL,
    is_elective boolean NOT NULL,
    elective_group character varying(24),
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_subject_credits CHECK (((credits IS NULL) OR (credits >= (0)::numeric))),
    CONSTRAINT ck_subject_semester CHECK (((semester >= 1) AND (semester <= 8)))
);


--
-- Name: syllabus_resources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.syllabus_resources (
    subject_id uuid NOT NULL,
    topic_id uuid,
    title character varying(200) NOT NULL,
    resource_uri text,
    access_scope public.resource_scope NOT NULL,
    uploaded_by uuid,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: syllabus_topics; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.syllabus_topics (
    subject_id uuid NOT NULL,
    kind public.topic_kind NOT NULL,
    unit_no smallint NOT NULL,
    topic_title character varying(200) NOT NULL,
    content text,
    coverage_status public.coverage_status NOT NULL,
    "position" integer NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_topic_unit CHECK ((unit_no >= 0))
);


--
-- Name: task_check_ins; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.task_check_ins (
    task_id uuid NOT NULL,
    student_id uuid NOT NULL,
    status public.task_status NOT NULL,
    difficulty public.task_difficulty,
    note text,
    minutes_spent integer,
    created_at timestamp with time zone NOT NULL,
    id uuid NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    email character varying(255) NOT NULL,
    password_hash character varying(255) NOT NULL,
    full_name character varying(120) NOT NULL,
    role public.user_role NOT NULL,
    status public.user_status NOT NULL,
    last_login_at timestamp with time zone,
    must_change_password boolean DEFAULT false NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: academic_records academic_records_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_records
    ADD CONSTRAINT academic_records_pkey PRIMARY KEY (id);


--
-- Name: academic_reports academic_reports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_reports
    ADD CONSTRAINT academic_reports_pkey PRIMARY KEY (id);


--
-- Name: academic_terms academic_terms_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_terms
    ADD CONSTRAINT academic_terms_name_key UNIQUE (name);


--
-- Name: academic_terms academic_terms_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_terms
    ADD CONSTRAINT academic_terms_pkey PRIMARY KEY (id);


--
-- Name: assessment_components assessment_components_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.assessment_components
    ADD CONSTRAINT assessment_components_pkey PRIMARY KEY (id);


--
-- Name: assessment_schemes assessment_schemes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.assessment_schemes
    ADD CONSTRAINT assessment_schemes_pkey PRIMARY KEY (id);


--
-- Name: attendance_records attendance_records_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance_records
    ADD CONSTRAINT attendance_records_pkey PRIMARY KEY (id);


--
-- Name: audit_log audit_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT audit_log_pkey PRIMARY KEY (id);


--
-- Name: auth_sessions auth_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_pkey PRIMARY KEY (id);


--
-- Name: auth_sessions auth_sessions_token_hash_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_token_hash_key UNIQUE (token_hash);


--
-- Name: data_quality_issues data_quality_issues_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.data_quality_issues
    ADD CONSTRAINT data_quality_issues_pkey PRIMARY KEY (id);


--
-- Name: departments departments_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_code_key UNIQUE (code);


--
-- Name: departments departments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.departments
    ADD CONSTRAINT departments_pkey PRIMARY KEY (id);


--
-- Name: faculty_profiles faculty_profiles_employee_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty_profiles
    ADD CONSTRAINT faculty_profiles_employee_code_key UNIQUE (employee_code);


--
-- Name: faculty_profiles faculty_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty_profiles
    ADD CONSTRAINT faculty_profiles_pkey PRIMARY KEY (user_id);


--
-- Name: feedback feedback_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.feedback
    ADD CONSTRAINT feedback_pkey PRIMARY KEY (id);


--
-- Name: follow_up_notes follow_up_notes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.follow_up_notes
    ADD CONSTRAINT follow_up_notes_pkey PRIMARY KEY (id);


--
-- Name: import_batches import_batches_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.import_batches
    ADD CONSTRAINT import_batches_pkey PRIMARY KEY (id);


--
-- Name: import_issues import_issues_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.import_issues
    ADD CONSTRAINT import_issues_pkey PRIMARY KEY (id);


--
-- Name: intervention_plans intervention_plans_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intervention_plans
    ADD CONSTRAINT intervention_plans_pkey PRIMARY KEY (id);


--
-- Name: notifications notifications_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_pkey PRIMARY KEY (id);


--
-- Name: performance_snapshots performance_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performance_snapshots
    ADD CONSTRAINT performance_snapshots_pkey PRIMARY KEY (id);


--
-- Name: plan_priorities plan_priorities_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.plan_priorities
    ADD CONSTRAINT plan_priorities_pkey PRIMARY KEY (id);


--
-- Name: plan_revisions plan_revisions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.plan_revisions
    ADD CONSTRAINT plan_revisions_pkey PRIMARY KEY (id);


--
-- Name: programmes programmes_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.programmes
    ADD CONSTRAINT programmes_code_key UNIQUE (code);


--
-- Name: programmes programmes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.programmes
    ADD CONSTRAINT programmes_pkey PRIMARY KEY (id);


--
-- Name: report_shares report_shares_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_shares
    ADD CONSTRAINT report_shares_pkey PRIMARY KEY (id);


--
-- Name: student_attention student_attention_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_attention
    ADD CONSTRAINT student_attention_pkey PRIMARY KEY (id);


--
-- Name: student_profiles student_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_profiles
    ADD CONSTRAINT student_profiles_pkey PRIMARY KEY (user_id);


--
-- Name: student_targets student_targets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_targets
    ADD CONSTRAINT student_targets_pkey PRIMARY KEY (id);


--
-- Name: study_plan_items study_plan_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_plan_items
    ADD CONSTRAINT study_plan_items_pkey PRIMARY KEY (id);


--
-- Name: study_plans study_plans_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_plans
    ADD CONSTRAINT study_plans_pkey PRIMARY KEY (id);


--
-- Name: study_tasks study_tasks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_tasks
    ADD CONSTRAINT study_tasks_pkey PRIMARY KEY (id);


--
-- Name: subjects subjects_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subjects
    ADD CONSTRAINT subjects_pkey PRIMARY KEY (id);


--
-- Name: syllabus_resources syllabus_resources_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.syllabus_resources
    ADD CONSTRAINT syllabus_resources_pkey PRIMARY KEY (id);


--
-- Name: syllabus_topics syllabus_topics_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.syllabus_topics
    ADD CONSTRAINT syllabus_topics_pkey PRIMARY KEY (id);


--
-- Name: task_check_ins task_check_ins_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_check_ins
    ADD CONSTRAINT task_check_ins_pkey PRIMARY KEY (id);


--
-- Name: attendance_records uq_attendance_identity; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance_records
    ADD CONSTRAINT uq_attendance_identity UNIQUE (student_id, subject_id, term);


--
-- Name: student_attention uq_attention_student_term; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_attention
    ADD CONSTRAINT uq_attention_student_term UNIQUE (student_id, term);


--
-- Name: assessment_components uq_component_code_per_scheme; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.assessment_components
    ADD CONSTRAINT uq_component_code_per_scheme UNIQUE (scheme_id, code);


--
-- Name: academic_records uq_record_identity; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_records
    ADD CONSTRAINT uq_record_identity UNIQUE (student_id, subject_id, term, assessment_type);


--
-- Name: assessment_schemes uq_scheme_regulation_course_type; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.assessment_schemes
    ADD CONSTRAINT uq_scheme_regulation_course_type UNIQUE (regulation, course_type);


--
-- Name: performance_snapshots uq_snapshot_subject_term; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performance_snapshots
    ADD CONSTRAINT uq_snapshot_subject_term UNIQUE (student_id, subject_id, term);


--
-- Name: subjects uq_subject_code_per_programme; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subjects
    ADD CONSTRAINT uq_subject_code_per_programme UNIQUE (programme_id, subject_code);


--
-- Name: student_targets uq_target_student_term; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_targets
    ADD CONSTRAINT uq_target_student_term UNIQUE (student_id, term);


--
-- Name: syllabus_topics uq_topic_per_unit; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.syllabus_topics
    ADD CONSTRAINT uq_topic_per_unit UNIQUE (subject_id, kind, unit_no, topic_title);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: ix_academic_records_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_academic_records_student_id ON public.academic_records USING btree (student_id);


--
-- Name: ix_academic_records_subject_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_academic_records_subject_id ON public.academic_records USING btree (subject_id);


--
-- Name: ix_academic_reports_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_academic_reports_student_id ON public.academic_reports USING btree (student_id);


--
-- Name: ix_assessment_components_scheme_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_assessment_components_scheme_id ON public.assessment_components USING btree (scheme_id);


--
-- Name: ix_attendance_records_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_attendance_records_student_id ON public.attendance_records USING btree (student_id);


--
-- Name: ix_attendance_records_subject_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_attendance_records_subject_id ON public.attendance_records USING btree (subject_id);


--
-- Name: ix_audit_log_actor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_log_actor_id ON public.audit_log USING btree (actor_id);


--
-- Name: ix_auth_sessions_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_auth_sessions_user_id ON public.auth_sessions USING btree (user_id);


--
-- Name: ix_data_quality_issues_record_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_data_quality_issues_record_id ON public.data_quality_issues USING btree (record_id);


--
-- Name: ix_feedback_plan_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_feedback_plan_id ON public.feedback USING btree (plan_id);


--
-- Name: ix_feedback_submitted_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_feedback_submitted_by ON public.feedback USING btree (submitted_by);


--
-- Name: ix_follow_up_notes_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_follow_up_notes_student_id ON public.follow_up_notes USING btree (student_id);


--
-- Name: ix_import_batches_uploaded_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_import_batches_uploaded_by ON public.import_batches USING btree (uploaded_by);


--
-- Name: ix_import_issues_batch_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_import_issues_batch_id ON public.import_issues USING btree (batch_id);


--
-- Name: ix_intervention_plans_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_intervention_plans_student_id ON public.intervention_plans USING btree (student_id);


--
-- Name: ix_notifications_recipient_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notifications_recipient_id ON public.notifications USING btree (recipient_id);


--
-- Name: ix_performance_snapshots_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_performance_snapshots_student_id ON public.performance_snapshots USING btree (student_id);


--
-- Name: ix_performance_snapshots_subject_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_performance_snapshots_subject_id ON public.performance_snapshots USING btree (subject_id);


--
-- Name: ix_plan_priorities_plan_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_plan_priorities_plan_id ON public.plan_priorities USING btree (plan_id);


--
-- Name: ix_plan_revisions_plan_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_plan_revisions_plan_id ON public.plan_revisions USING btree (plan_id);


--
-- Name: ix_report_shares_report_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_report_shares_report_id ON public.report_shares USING btree (report_id);


--
-- Name: ix_report_shares_shared_with_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_report_shares_shared_with_id ON public.report_shares USING btree (shared_with_id);


--
-- Name: ix_student_attention_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_student_attention_student_id ON public.student_attention USING btree (student_id);


--
-- Name: ix_student_profiles_mentor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_student_profiles_mentor_id ON public.student_profiles USING btree (mentor_id);


--
-- Name: ix_student_profiles_roll_number; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_student_profiles_roll_number ON public.student_profiles USING btree (roll_number);


--
-- Name: ix_student_targets_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_student_targets_student_id ON public.student_targets USING btree (student_id);


--
-- Name: ix_study_plan_items_study_plan_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_study_plan_items_study_plan_id ON public.study_plan_items USING btree (study_plan_id);


--
-- Name: ix_study_plans_plan_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_study_plans_plan_id ON public.study_plans USING btree (plan_id);


--
-- Name: ix_study_plans_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_study_plans_student_id ON public.study_plans USING btree (student_id);


--
-- Name: ix_study_tasks_plan_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_study_tasks_plan_id ON public.study_tasks USING btree (plan_id);


--
-- Name: ix_study_tasks_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_study_tasks_student_id ON public.study_tasks USING btree (student_id);


--
-- Name: ix_study_tasks_task_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_study_tasks_task_date ON public.study_tasks USING btree (task_date);


--
-- Name: ix_subjects_programme_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_subjects_programme_id ON public.subjects USING btree (programme_id);


--
-- Name: ix_subjects_subject_code; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_subjects_subject_code ON public.subjects USING btree (subject_code);


--
-- Name: ix_syllabus_resources_subject_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_syllabus_resources_subject_id ON public.syllabus_resources USING btree (subject_id);


--
-- Name: ix_syllabus_topics_subject_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_syllabus_topics_subject_id ON public.syllabus_topics USING btree (subject_id);


--
-- Name: ix_task_check_ins_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_task_check_ins_student_id ON public.task_check_ins USING btree (student_id);


--
-- Name: ix_task_check_ins_task_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_task_check_ins_task_id ON public.task_check_ins USING btree (task_id);


--
-- Name: ix_users_email; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_users_email ON public.users USING btree (email);


--
-- Name: academic_records academic_records_source_file_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_records
    ADD CONSTRAINT academic_records_source_file_id_fkey FOREIGN KEY (source_file_id) REFERENCES public.import_batches(id) ON DELETE SET NULL;


--
-- Name: academic_records academic_records_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_records
    ADD CONSTRAINT academic_records_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: academic_records academic_records_subject_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_records
    ADD CONSTRAINT academic_records_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE RESTRICT;


--
-- Name: academic_reports academic_reports_generated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_reports
    ADD CONSTRAINT academic_reports_generated_by_fkey FOREIGN KEY (generated_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: academic_reports academic_reports_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_reports
    ADD CONSTRAINT academic_reports_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: assessment_components assessment_components_scheme_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.assessment_components
    ADD CONSTRAINT assessment_components_scheme_id_fkey FOREIGN KEY (scheme_id) REFERENCES public.assessment_schemes(id) ON DELETE CASCADE;


--
-- Name: attendance_records attendance_records_source_file_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance_records
    ADD CONSTRAINT attendance_records_source_file_id_fkey FOREIGN KEY (source_file_id) REFERENCES public.import_batches(id) ON DELETE SET NULL;


--
-- Name: attendance_records attendance_records_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance_records
    ADD CONSTRAINT attendance_records_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: attendance_records attendance_records_subject_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance_records
    ADD CONSTRAINT attendance_records_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE RESTRICT;


--
-- Name: audit_log audit_log_actor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT audit_log_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: auth_sessions auth_sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: data_quality_issues data_quality_issues_record_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.data_quality_issues
    ADD CONSTRAINT data_quality_issues_record_id_fkey FOREIGN KEY (record_id) REFERENCES public.academic_records(id) ON DELETE CASCADE;


--
-- Name: data_quality_issues data_quality_issues_resolved_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.data_quality_issues
    ADD CONSTRAINT data_quality_issues_resolved_by_fkey FOREIGN KEY (resolved_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: faculty_profiles faculty_profiles_department_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty_profiles
    ADD CONSTRAINT faculty_profiles_department_id_fkey FOREIGN KEY (department_id) REFERENCES public.departments(id) ON DELETE RESTRICT;


--
-- Name: faculty_profiles faculty_profiles_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty_profiles
    ADD CONSTRAINT faculty_profiles_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: feedback feedback_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.feedback
    ADD CONSTRAINT feedback_plan_id_fkey FOREIGN KEY (plan_id) REFERENCES public.intervention_plans(id) ON DELETE CASCADE;


--
-- Name: feedback feedback_report_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.feedback
    ADD CONSTRAINT feedback_report_id_fkey FOREIGN KEY (report_id) REFERENCES public.academic_reports(id) ON DELETE CASCADE;


--
-- Name: feedback feedback_submitted_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.feedback
    ADD CONSTRAINT feedback_submitted_by_fkey FOREIGN KEY (submitted_by) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: follow_up_notes follow_up_notes_faculty_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.follow_up_notes
    ADD CONSTRAINT follow_up_notes_faculty_id_fkey FOREIGN KEY (faculty_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: follow_up_notes follow_up_notes_report_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.follow_up_notes
    ADD CONSTRAINT follow_up_notes_report_id_fkey FOREIGN KEY (report_id) REFERENCES public.academic_reports(id) ON DELETE SET NULL;


--
-- Name: follow_up_notes follow_up_notes_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.follow_up_notes
    ADD CONSTRAINT follow_up_notes_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: import_batches import_batches_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.import_batches
    ADD CONSTRAINT import_batches_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: import_issues import_issues_batch_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.import_issues
    ADD CONSTRAINT import_issues_batch_id_fkey FOREIGN KEY (batch_id) REFERENCES public.import_batches(id) ON DELETE CASCADE;


--
-- Name: intervention_plans intervention_plans_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intervention_plans
    ADD CONSTRAINT intervention_plans_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: intervention_plans intervention_plans_parent_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intervention_plans
    ADD CONSTRAINT intervention_plans_parent_plan_id_fkey FOREIGN KEY (parent_plan_id) REFERENCES public.intervention_plans(id) ON DELETE SET NULL;


--
-- Name: intervention_plans intervention_plans_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intervention_plans
    ADD CONSTRAINT intervention_plans_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: intervention_plans intervention_plans_target_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.intervention_plans
    ADD CONSTRAINT intervention_plans_target_id_fkey FOREIGN KEY (target_id) REFERENCES public.student_targets(id) ON DELETE SET NULL;


--
-- Name: notifications notifications_recipient_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_recipient_id_fkey FOREIGN KEY (recipient_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: notifications notifications_report_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_report_id_fkey FOREIGN KEY (report_id) REFERENCES public.academic_reports(id) ON DELETE CASCADE;


--
-- Name: notifications notifications_task_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_task_id_fkey FOREIGN KEY (task_id) REFERENCES public.study_tasks(id) ON DELETE CASCADE;


--
-- Name: performance_snapshots performance_snapshots_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performance_snapshots
    ADD CONSTRAINT performance_snapshots_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: performance_snapshots performance_snapshots_subject_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performance_snapshots
    ADD CONSTRAINT performance_snapshots_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE CASCADE;


--
-- Name: plan_priorities plan_priorities_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.plan_priorities
    ADD CONSTRAINT plan_priorities_plan_id_fkey FOREIGN KEY (plan_id) REFERENCES public.intervention_plans(id) ON DELETE CASCADE;


--
-- Name: plan_priorities plan_priorities_subject_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.plan_priorities
    ADD CONSTRAINT plan_priorities_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE RESTRICT;


--
-- Name: plan_priorities plan_priorities_topic_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.plan_priorities
    ADD CONSTRAINT plan_priorities_topic_id_fkey FOREIGN KEY (topic_id) REFERENCES public.syllabus_topics(id) ON DELETE SET NULL;


--
-- Name: plan_revisions plan_revisions_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.plan_revisions
    ADD CONSTRAINT plan_revisions_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: plan_revisions plan_revisions_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.plan_revisions
    ADD CONSTRAINT plan_revisions_plan_id_fkey FOREIGN KEY (plan_id) REFERENCES public.intervention_plans(id) ON DELETE CASCADE;


--
-- Name: programmes programmes_department_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.programmes
    ADD CONSTRAINT programmes_department_id_fkey FOREIGN KEY (department_id) REFERENCES public.departments(id) ON DELETE RESTRICT;


--
-- Name: report_shares report_shares_report_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_shares
    ADD CONSTRAINT report_shares_report_id_fkey FOREIGN KEY (report_id) REFERENCES public.academic_reports(id) ON DELETE CASCADE;


--
-- Name: report_shares report_shares_shared_with_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_shares
    ADD CONSTRAINT report_shares_shared_with_id_fkey FOREIGN KEY (shared_with_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: student_attention student_attention_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_attention
    ADD CONSTRAINT student_attention_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: student_profiles student_profiles_mentor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_profiles
    ADD CONSTRAINT student_profiles_mentor_id_fkey FOREIGN KEY (mentor_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: student_profiles student_profiles_programme_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_profiles
    ADD CONSTRAINT student_profiles_programme_id_fkey FOREIGN KEY (programme_id) REFERENCES public.programmes(id) ON DELETE RESTRICT;


--
-- Name: student_profiles student_profiles_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_profiles
    ADD CONSTRAINT student_profiles_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: student_targets student_targets_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_targets
    ADD CONSTRAINT student_targets_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: study_plan_items study_plan_items_study_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_plan_items
    ADD CONSTRAINT study_plan_items_study_plan_id_fkey FOREIGN KEY (study_plan_id) REFERENCES public.study_plans(id) ON DELETE CASCADE;


--
-- Name: study_plan_items study_plan_items_subject_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_plan_items
    ADD CONSTRAINT study_plan_items_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE RESTRICT;


--
-- Name: study_plan_items study_plan_items_topic_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_plan_items
    ADD CONSTRAINT study_plan_items_topic_id_fkey FOREIGN KEY (topic_id) REFERENCES public.syllabus_topics(id) ON DELETE SET NULL;


--
-- Name: study_plans study_plans_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_plans
    ADD CONSTRAINT study_plans_plan_id_fkey FOREIGN KEY (plan_id) REFERENCES public.intervention_plans(id) ON DELETE CASCADE;


--
-- Name: study_plans study_plans_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_plans
    ADD CONSTRAINT study_plans_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: study_tasks study_tasks_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_tasks
    ADD CONSTRAINT study_tasks_plan_id_fkey FOREIGN KEY (plan_id) REFERENCES public.intervention_plans(id) ON DELETE CASCADE;


--
-- Name: study_tasks study_tasks_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_tasks
    ADD CONSTRAINT study_tasks_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: study_tasks study_tasks_study_plan_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_tasks
    ADD CONSTRAINT study_tasks_study_plan_item_id_fkey FOREIGN KEY (study_plan_item_id) REFERENCES public.study_plan_items(id) ON DELETE SET NULL;


--
-- Name: study_tasks study_tasks_subject_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_tasks
    ADD CONSTRAINT study_tasks_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE RESTRICT;


--
-- Name: study_tasks study_tasks_topic_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.study_tasks
    ADD CONSTRAINT study_tasks_topic_id_fkey FOREIGN KEY (topic_id) REFERENCES public.syllabus_topics(id) ON DELETE SET NULL;


--
-- Name: subjects subjects_programme_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subjects
    ADD CONSTRAINT subjects_programme_id_fkey FOREIGN KEY (programme_id) REFERENCES public.programmes(id) ON DELETE RESTRICT;


--
-- Name: syllabus_resources syllabus_resources_subject_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.syllabus_resources
    ADD CONSTRAINT syllabus_resources_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE CASCADE;


--
-- Name: syllabus_resources syllabus_resources_topic_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.syllabus_resources
    ADD CONSTRAINT syllabus_resources_topic_id_fkey FOREIGN KEY (topic_id) REFERENCES public.syllabus_topics(id) ON DELETE SET NULL;


--
-- Name: syllabus_resources syllabus_resources_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.syllabus_resources
    ADD CONSTRAINT syllabus_resources_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: syllabus_topics syllabus_topics_subject_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.syllabus_topics
    ADD CONSTRAINT syllabus_topics_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE CASCADE;


--
-- Name: task_check_ins task_check_ins_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_check_ins
    ADD CONSTRAINT task_check_ins_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;


--
-- Name: task_check_ins task_check_ins_task_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.task_check_ins
    ADD CONSTRAINT task_check_ins_task_id_fkey FOREIGN KEY (task_id) REFERENCES public.study_tasks(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--



--
-- Additions for the final delivery: faculty notes and periodic tests.
-- Written in the same shape as the dump above so the file stays one readable
-- snapshot. The tables themselves are created by SQLAlchemy on API startup.
--

CREATE TYPE public.test_audience AS ENUM (
    'ALL',
    'TARGETED'
);

CREATE TABLE public.subject_notes (
    subject_id uuid NOT NULL,
    topic_id uuid,
    unit_no smallint,
    title character varying(200) NOT NULL,
    body text NOT NULL,
    published boolean NOT NULL,
    created_by uuid NOT NULL,
    published_at timestamp with time zone,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_note_title CHECK ((length(btrim((title)::text)) > 0)),
    CONSTRAINT ck_note_unit CHECK (((unit_no IS NULL) OR (unit_no >= 0)))
);

CREATE TABLE public.periodic_tests (
    subject_id uuid NOT NULL,
    term character varying(60) NOT NULL,
    title character varying(160) NOT NULL,
    syllabus_scope character varying(200),
    unit_from smallint NOT NULL,
    unit_to smallint NOT NULL,
    scheduled_on date NOT NULL,
    max_marks numeric(6,2) NOT NULL,
    audience public.test_audience NOT NULL,
    rationale text,
    created_by uuid NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_test_max_marks CHECK ((max_marks > (0)::numeric)),
    CONSTRAINT ck_test_units CHECK (((unit_from >= 0) AND (unit_to >= 0)))
);

CREATE TABLE public.periodic_test_results (
    test_id uuid NOT NULL,
    student_id uuid NOT NULL,
    marks numeric(6,2),
    baseline_percent numeric(5,2),
    remarks text,
    recorded_at timestamp with time zone NOT NULL,
    recorded_by uuid,
    id uuid NOT NULL,
    CONSTRAINT uq_test_result_student UNIQUE (test_id, student_id)
);

CREATE INDEX ix_subject_notes_subject_id ON public.subject_notes USING btree (subject_id);
CREATE INDEX ix_subject_notes_created_by ON public.subject_notes USING btree (created_by);
CREATE INDEX ix_periodic_tests_subject_id ON public.periodic_tests USING btree (subject_id);
CREATE INDEX ix_periodic_tests_term ON public.periodic_tests USING btree (term);
CREATE INDEX ix_periodic_test_results_test_id ON public.periodic_test_results USING btree (test_id);
CREATE INDEX ix_periodic_test_results_student_id ON public.periodic_test_results USING btree (student_id);

ALTER TABLE ONLY public.subject_notes
    ADD CONSTRAINT subject_notes_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.periodic_tests
    ADD CONSTRAINT periodic_tests_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.periodic_test_results
    ADD CONSTRAINT periodic_test_results_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.subject_notes
    ADD CONSTRAINT subject_notes_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.subject_notes
    ADD CONSTRAINT subject_notes_topic_id_fkey FOREIGN KEY (topic_id) REFERENCES public.syllabus_topics(id) ON DELETE SET NULL;
ALTER TABLE ONLY public.subject_notes
    ADD CONSTRAINT subject_notes_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;
ALTER TABLE ONLY public.periodic_tests
    ADD CONSTRAINT periodic_tests_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.subjects(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.periodic_tests
    ADD CONSTRAINT periodic_tests_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id) ON DELETE RESTRICT;
ALTER TABLE ONLY public.periodic_test_results
    ADD CONSTRAINT periodic_test_results_test_id_fkey FOREIGN KEY (test_id) REFERENCES public.periodic_tests(id) ON DELETE CASCADE;
ALTER TABLE ONLY public.periodic_test_results
    ADD CONSTRAINT periodic_test_results_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student_profiles(user_id) ON DELETE CASCADE;
ALTER TABLE ONLY public.periodic_test_results
    ADD CONSTRAINT periodic_test_results_recorded_by_fkey FOREIGN KEY (recorded_by) REFERENCES public.users(id) ON DELETE SET NULL;

-- Phase 6: published catalogue metadata is separate from authentication.
CREATE TABLE public.curriculum_sources (
    programme_id uuid PRIMARY KEY REFERENCES public.programmes(id) ON DELETE CASCADE,
    pdf_url text NOT NULL,
    applicable_from varchar(12) NOT NULL
);
CREATE TABLE public.faculty_directory_entries (
    id uuid PRIMARY KEY,
    department_id uuid NOT NULL REFERENCES public.departments(id) ON DELETE CASCADE,
    full_name varchar(160) NOT NULL,
    designation varchar(180) NOT NULL,
    source_url text NOT NULL,
    CONSTRAINT uq_faculty_directory_name UNIQUE (department_id, full_name)
);
CREATE INDEX ix_faculty_directory_entries_department_id ON public.faculty_directory_entries(department_id);
