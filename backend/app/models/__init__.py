"""Import every model so Base.metadata knows the full schema."""
from app.models.base import Base
from app.models.enums import (
    Aggregation, AssessmentType, AttentionLevel, ComponentCategory, CourseCategory, CourseType,
    CoverageStatus, Difficulty, ImportKind, ImportStatus, IssueType, NotificationEvent,
    ClassroomEnrollmentSource, ClassroomPostKind, ClassroomResourceKind,
    ClassificationBand, PeriodicTestKind, PerformanceBand, PlanStatus, QualityStatus, ReportType, ResourceScope, RevisionTrigger, Role,
    StudyPlanStatus, TaskStatus, TestAudience, TopicKind, Trend, UserStatus,
)
from app.models.user import (
    AuthSession, CurriculumSource, Department, FacultyDirectoryEntry, FacultyProfile, Programme, StudentProfile, User,
)
from app.models.academics import (
    AcademicRecord, AcademicTerm, AttendanceRecord, ImportBatch, ImportIssue, Subject,
)
from app.models.assessment import AssessmentComponent, AssessmentScheme
from app.models.syllabus import SyllabusResource, SyllabusTopic
from app.models.performance import PerformanceSnapshot, StudentAttention
from app.models.planning import (
    InterventionPlan, PlanPriority, PlanRevision, StudentTarget, StudyPlan, StudyPlanItem,
)
from app.models.tasks import StudyTask, TaskCheckIn
from app.models.reports import AcademicReport, FollowUpNote, FollowUpReport, Notification, ReportShare
from app.models.feedback import AuditLog, DataQualityIssue, Feedback
from app.models.notes import PeriodicTest, PeriodicTestResult, SubjectNote
from app.models.classrooms import Classroom, ClassroomEnrollment, ClassroomPost, ClassroomResource
from app.models.classification import StudentClassification
from app.models.agents import AgentFeedback, AgentMessage, AgentRun, AgentStep
from app.models.rag import Document, DocumentChunk

__all__ = [
    "Base", "Aggregation", "AssessmentType", "AttentionLevel", "ComponentCategory",
    "CourseCategory", "CourseType", "CoverageStatus", "Difficulty", "ImportKind", "ImportStatus",
    "IssueType", "NotificationEvent", "PerformanceBand", "PlanStatus", "ReportType",
    "RevisionTrigger", "Role", "StudyPlanStatus", "TaskStatus", "TopicKind", "Trend",
    "UserStatus", "QualityStatus", "ResourceScope", "AuthSession", "Department", "FacultyProfile",
    "CurriculumSource", "FacultyDirectoryEntry", "Programme", "StudentProfile", "User", "AcademicRecord", "AcademicTerm", "AttendanceRecord",
    "ImportBatch", "ImportIssue", "Subject", "AssessmentComponent", "AssessmentScheme",
    "SyllabusResource", "SyllabusTopic", "PerformanceSnapshot", "StudentAttention",
    "InterventionPlan", "PlanPriority", "PlanRevision", "StudentTarget", "StudyPlan",
    "StudyPlanItem", "StudyTask", "TaskCheckIn", "AcademicReport", "FollowUpNote", "FollowUpReport", "Notification",
    "ReportShare", "AuditLog", "DataQualityIssue", "Feedback", "TestAudience",
    "SubjectNote", "PeriodicTest", "PeriodicTestResult", "Classroom", "ClassroomEnrollment",
    "ClassroomPost", "ClassroomResource", "ClassroomEnrollmentSource", "ClassroomPostKind",
    "ClassroomResourceKind", "ClassificationBand", "PeriodicTestKind", "StudentClassification",
    "AgentRun", "AgentStep", "AgentMessage", "AgentFeedback",
    "Document", "DocumentChunk",
]
