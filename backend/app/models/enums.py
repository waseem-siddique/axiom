"""Enum types used across the schema.

Each Python enum is bound to one named PostgreSQL enum type, defined once here so
every table that needs it reuses the same database type.
"""
import enum

from sqlalchemy import Enum as SAEnum


class Role(str, enum.Enum):
    STUDENT = "STUDENT"
    FACULTY = "FACULTY"
    ADMIN = "ADMIN"


class UserStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    PENDING = "PENDING"


class CourseType(str, enum.Enum):
    """How a course is taught and therefore how it is assessed."""

    THEORY = "THEORY"
    LAB = "LAB"
    DRAWING = "DRAWING"
    PROJECT = "PROJECT"
    INTERNAL = "INTERNAL"  # internal-only course, no semester end exam
    MANDATORY = "MANDATORY"  # zero-credit mandatory course


class CourseCategory(str, enum.Enum):
    """R23 course category codes: basic science, engineering science, professional core, etc."""

    BS = "BS"
    ES = "ES"
    PC = "PC"
    HS = "HS"
    MC = "MC"
    PE = "PE"
    OE = "OE"


class AssessmentType(str, enum.Enum):
    """One value per assessment component. Names match the KITS/JNTUH pattern."""

    # Legacy overall buckets, kept so older rows still read.
    INTERNAL = "INTERNAL"
    MID_TERM = "MID_TERM"
    SEMESTER_END = "SEMESTER_END"
    LAB = "LAB"
    OTHER = "OTHER"

    # Theory components
    MID_1 = "MID_1"
    MID_2 = "MID_2"
    ASSIGNMENT = "ASSIGNMENT"
    VIVA = "VIVA"
    QUIZ = "QUIZ"
    END_SEMESTER = "END_SEMESTER"

    # Laboratory components
    LAB_WRITEUP = "LAB_WRITEUP"
    LAB_VIVA = "LAB_VIVA"
    LAB_INTERNAL_EXAM = "LAB_INTERNAL_EXAM"
    LAB_REPORT = "LAB_REPORT"
    LAB_EXTERNAL_EXAM = "LAB_EXTERNAL_EXAM"

    # Drawing and project components
    DRAWING_DAY_TO_DAY = "DRAWING_DAY_TO_DAY"
    PROJECT_GUIDE = "PROJECT_GUIDE"
    PROJECT_REVIEW = "PROJECT_REVIEW"
    PROJECT_EXTERNAL = "PROJECT_EXTERNAL"
    BASELINE = "BASELINE"


class ClassificationBand(str, enum.Enum):
    CRITICAL = "CRITICAL"
    WATCH = "WATCH"
    REGULAR = "REGULAR"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class PeriodicTestKind(str, enum.Enum):
    TOPIC = "TOPIC"
    UNIT = "UNIT"
    BASELINE = "BASELINE"
    FOLLOWUP = "FOLLOWUP"


class ComponentCategory(str, enum.Enum):
    CIE = "CIE"  # continuous internal evaluation
    SEE = "SEE"  # semester end examination


class Aggregation(str, enum.Enum):
    """How components inside one group combine."""

    SUM = "SUM"
    AVERAGE = "AVERAGE"


class TopicKind(str, enum.Enum):
    UNIT = "UNIT"
    TOPIC = "TOPIC"
    EXPERIMENT = "EXPERIMENT"


class QualityStatus(str, enum.Enum):
    VALID = "VALID"
    WARNING = "WARNING"
    REJECTED = "REJECTED"


class ImportStatus(str, enum.Enum):
    PENDING = "PENDING"
    VALIDATED = "VALIDATED"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class ImportKind(str, enum.Enum):
    MARKS = "MARKS"
    ATTENDANCE = "ATTENDANCE"


class CoverageStatus(str, enum.Enum):
    NOT_STARTED = "NOT_STARTED"
    PARTIAL = "PARTIAL"
    COVERED = "COVERED"


class ResourceScope(str, enum.Enum):
    ALL = "ALL"
    STUDENT = "STUDENT"
    FACULTY = "FACULTY"


class Trend(str, enum.Enum):
    IMPROVING = "IMPROVING"
    STABLE = "STABLE"
    DECLINING = "DECLINING"


class PerformanceBand(str, enum.Enum):
    STRONG = "STRONG"
    AVERAGE = "AVERAGE"
    WEAK = "WEAK"


class AttentionLevel(str, enum.Enum):
    OK = "OK"
    WATCH = "WATCH"
    CRITICAL = "CRITICAL"


class PlanStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    SHARED = "SHARED"
    ACTIVE = "ACTIVE"
    REVISED = "REVISED"
    CLOSED = "CLOSED"


class StudyPlanStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class RevisionTrigger(str, enum.Enum):
    FEEDBACK = "FEEDBACK"
    PERFORMANCE = "PERFORMANCE"
    DATA_QUALITY = "DATA_QUALITY"
    MANUAL = "MANUAL"


class TaskStatus(str, enum.Enum):
    PENDING = "PENDING"
    DONE = "DONE"
    MISSED = "MISSED"
    RECOVERED = "RECOVERED"


class Difficulty(str, enum.Enum):
    EASY = "EASY"
    MODERATE = "MODERATE"
    DIFFICULT = "DIFFICULT"


class ReportType(str, enum.Enum):
    INDIVIDUAL = "INDIVIDUAL"
    GROUP = "GROUP"
    PROGRESS = "PROGRESS"
    DATA_QUALITY = "DATA_QUALITY"


class NotificationEvent(str, enum.Enum):
    REPORT = "REPORT"
    TASK = "TASK"
    REMINDER = "REMINDER"
    FOLLOW_UP = "FOLLOW_UP"


class TestAudience(str, enum.Enum):
    ALL = "ALL"
    # Only the students the analysis flagged in this subject.
    TARGETED = "TARGETED"


class ClassroomEnrollmentSource(str, enum.Enum):
    CODE = "CODE"
    IMPORT = "IMPORT"
    ASSIGNED = "ASSIGNED"


class ClassroomPostKind(str, enum.Enum):
    ANNOUNCEMENT = "ANNOUNCEMENT"
    MATERIAL = "MATERIAL"
    TEST = "TEST"
    MARKS = "MARKS"
    NOTE = "NOTE"


class ClassroomResourceKind(str, enum.Enum):
    SYLLABUS = "SYLLABUS"
    NOTE = "NOTE"
    PDF = "PDF"
    LINK = "LINK"


class IssueType(str, enum.Enum):
    MISSING = "MISSING"
    DUPLICATE = "DUPLICATE"
    STALE = "STALE"
    INVALID = "INVALID"
    UNKNOWN_STUDENT = "UNKNOWN_STUDENT"
    UNKNOWN_SUBJECT = "UNKNOWN_SUBJECT"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    UNKNOWN_COMPONENT = "UNKNOWN_COMPONENT"


def pg_enum(py_enum: type[enum.Enum], name: str) -> SAEnum:
    return SAEnum(py_enum, name=name, native_enum=True, validate_strings=True)


# Shared type instances (created once per database).
role_enum = pg_enum(Role, "user_role")
user_status_enum = pg_enum(UserStatus, "user_status")
course_type_enum = pg_enum(CourseType, "course_type")
course_category_enum = pg_enum(CourseCategory, "course_category")
assessment_type_enum = pg_enum(AssessmentType, "assessment_type")
component_category_enum = pg_enum(ComponentCategory, "component_category")
aggregation_enum = pg_enum(Aggregation, "aggregation_rule")
topic_kind_enum = pg_enum(TopicKind, "topic_kind")
quality_status_enum = pg_enum(QualityStatus, "quality_status")
import_status_enum = pg_enum(ImportStatus, "import_status")
import_kind_enum = pg_enum(ImportKind, "import_kind")
coverage_status_enum = pg_enum(CoverageStatus, "coverage_status")
resource_scope_enum = pg_enum(ResourceScope, "resource_scope")
trend_enum = pg_enum(Trend, "performance_trend")
band_enum = pg_enum(PerformanceBand, "performance_band")
attention_level_enum = pg_enum(AttentionLevel, "attention_level")
plan_status_enum = pg_enum(PlanStatus, "plan_status")
study_plan_status_enum = pg_enum(StudyPlanStatus, "study_plan_status")
revision_trigger_enum = pg_enum(RevisionTrigger, "revision_trigger")
task_status_enum = pg_enum(TaskStatus, "task_status")
difficulty_enum = pg_enum(Difficulty, "task_difficulty")
report_type_enum = pg_enum(ReportType, "report_type")
notification_event_enum = pg_enum(NotificationEvent, "notification_event")
issue_type_enum = pg_enum(IssueType, "issue_type")
test_audience_enum = pg_enum(TestAudience, "test_audience")
classroom_enrollment_source_enum = pg_enum(ClassroomEnrollmentSource, "classroom_enrollment_source")
classroom_post_kind_enum = pg_enum(ClassroomPostKind, "classroom_post_kind")
classroom_resource_kind_enum = pg_enum(ClassroomResourceKind, "classroom_resource_kind")
classification_band_enum = pg_enum(ClassificationBand, "classification_band")
periodic_test_kind_enum = pg_enum(PeriodicTestKind, "periodic_test_kind")
