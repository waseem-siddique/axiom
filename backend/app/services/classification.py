"""Deterministic, evidence-backed student classification for each classroom."""
from __future__ import annotations

import math
import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AcademicRecord, AcademicTerm, AssessmentType, Classroom, ClassroomEnrollment,
    ClassificationBand, PeriodicTest, StudentClassification, StudentProfile, Subject, User,
)

ASSESSMENTS = (AssessmentType.BASELINE, AssessmentType.MID_1, AssessmentType.MID_2)


def watch_percent(settings=None) -> float:
    """Upper score boundary for the WATCH band (same rule as quiz evaluation)."""
    cfg = settings or get_settings()
    return min(100.0, float(cfg.critical_percent) + 15.0)


def band_for_score(score: float, settings=None) -> tuple[ClassificationBand, str]:
    """Map a percentage score to the shared classroom band vocabulary."""
    cfg = settings or get_settings()
    critical = float(cfg.critical_percent)
    watch = watch_percent(cfg)
    if score < critical:
        return (
            ClassificationBand.CRITICAL,
            f"Score {score:.1f}% is below the {critical:g}% critical threshold.",
        )
    if score < watch:
        return (
            ClassificationBand.WATCH,
            f"Score {score:.1f}% is below the {watch:g}% watch threshold.",
        )
    return (
        ClassificationBand.REGULAR,
        f"Score {score:.1f}% is at or above the {watch:g}% watch threshold.",
    )


def _weights() -> dict[AssessmentType, float]:
    settings = get_settings()
    values = {
        AssessmentType.BASELINE: settings.classification_baseline_weight,
        AssessmentType.MID_1: settings.classification_mid1_weight,
        AssessmentType.MID_2: settings.classification_mid2_weight,
    }
    if any(value < 0 for value in values.values()) or sum(values.values()) <= 0:
        raise ValueError("Classification weights must be non-negative with a positive total")
    return values


def _percent(record: AcademicRecord | None) -> float | None:
    if record is None or record.marks is None or record.max_marks is None or record.max_marks <= 0:
        return None
    return float(record.marks) * 100.0 / float(record.max_marks)


def _one_student(
    *, student_id: uuid.UUID, full_name: str, roll_number: str,
    record_map: dict[AssessmentType, AcademicRecord], subject: Subject,
    cohort_size: int, rank: int | None, in_bottom_quantile: bool,
) -> dict:
    configured = _weights()
    percentages = {assessment: _percent(record_map.get(assessment)) for assessment in ASSESSMENTS}
    available = [assessment for assessment in ASSESSMENTS if percentages[assessment] is not None]
    available_weight = sum(configured[assessment] for assessment in available)
    if available and available_weight <= 0:
        raise ValueError("At least one configured weight must be positive for recorded assessments")

    assessment_evidence = []
    for assessment in ASSESSMENTS:
        record = record_map.get(assessment)
        percent = percentages[assessment]
        applied_weight = configured[assessment] / available_weight if percent is not None else 0.0
        assessment_evidence.append({
            "assessment": assessment.value,
            "present": percent is not None,
            "marks": float(record.marks) if record and record.marks is not None else None,
            "max_marks": float(record.max_marks) if record and record.max_marks is not None else None,
            "percent": round(percent, 4) if percent is not None else None,
            "configured_weight": configured[assessment],
            "applied_weight": round(applied_weight, 6),
            "weighted_points": round(percent * applied_weight, 4) if percent is not None else 0.0,
        })

    score = None
    if available:
        score = round(sum(percentages[a] * configured[a] / available_weight for a in available), 2)
    mid1, mid2 = percentages[AssessmentType.MID_1], percentages[AssessmentType.MID_2]
    trend = round(mid2 - mid1, 2) if mid1 is not None and mid2 is not None else None
    settings = get_settings()
    coverage = len(available)
    if coverage < 2:
        band = ClassificationBand.INSUFFICIENT_DATA
        if coverage == 0:
            reason = "No baseline, Mid 1, or Mid 2 marks are recorded for this classroom term."
        else:
            reason = f"Only {coverage} of 3 assessments has marks; at least 2 are required for classification."
    elif score is not None and (
        score < settings.critical_percent or in_bottom_quantile
    ):
        band = ClassificationBand.CRITICAL
        if score < settings.critical_percent:
            reason = f"Weighted score {score:.1f}% is below the {settings.critical_percent:g}% critical threshold."
        else:
            reason = (
                f"Rank {rank} of {cohort_size} is in the bottom "
                f"{settings.critical_quantile * 100:g}% by weighted score."
            )
    elif score is not None and score < watch_percent(settings):
        band = ClassificationBand.WATCH
        reason = (
            f"Weighted score {score:.1f}% is below the {watch_percent(settings):g}% watch threshold."
        )
    else:
        band = ClassificationBand.REGULAR
        reason = (
            f"Weighted score {score:.1f}% is at or above the {watch_percent(settings):g}% watch threshold "
            "and outside the critical rank slice."
        )

    trend_signal = None
    if trend is not None:
        direction = "increased" if trend > 0 else "decreased" if trend < 0 else "was unchanged"
        trend_signal = f"Mid 2 {direction} {abs(trend):.1f} percentage points from Mid 1."

    credits = float(subject.credits or 0)
    if credits <= 0:
        credits = 1.0
    contribution = {
        "subject_id": str(subject.id),
        "subject_code": subject.subject_code,
        "subject_name": subject.subject_name,
        "credits": credits,
        "subject_score": score,
        "assessments": assessment_evidence,
        "trend_percent": trend,
        "trend_signal": trend_signal,
    }
    evidence = {
        "reason": reason,
        "assessments_present": [assessment.value for assessment in available],
        "assessment_count": coverage,
        "required_assessments": 2,
        "rank_in_bottom_quantile": in_bottom_quantile if rank is not None else False,
        "trend_signal": trend_signal,
        "subjects": [contribution],
    }
    return {
        "student_id": student_id,
        "full_name": full_name,
        "roll_number": roll_number,
        "score": score,
        "band": band,
        "rank": rank,
        "cohort_size": cohort_size,
        "contributions": evidence,
    }


def recompute_classroom(db: Session, classroom: Classroom | uuid.UUID) -> dict:
    """Store a new reproducible snapshot for every enrolled student in a room."""
    room = classroom if isinstance(classroom, Classroom) else db.get(Classroom, classroom)
    if room is None:
        raise ValueError("Classroom not found")
    term = db.get(AcademicTerm, room.term_id)
    subject = db.get(Subject, room.subject_id)
    if term is None or subject is None:
        raise ValueError("Classroom subject or term is missing")

    roster = db.execute(
        select(StudentProfile, User)
        .join(ClassroomEnrollment, ClassroomEnrollment.student_id == StudentProfile.user_id)
        .join(User, User.id == StudentProfile.user_id)
        .where(ClassroomEnrollment.classroom_id == room.id)
        .order_by(StudentProfile.roll_number, StudentProfile.user_id)
    ).all()
    student_ids = [profile.user_id for profile, _ in roster]
    records: dict[uuid.UUID, dict[AssessmentType, AcademicRecord]] = {}
    if student_ids:
        rows = db.scalars(select(AcademicRecord).where(
            AcademicRecord.student_id.in_(student_ids),
            AcademicRecord.subject_id == room.subject_id,
            AcademicRecord.term == term.name,
            AcademicRecord.assessment_type.in_(ASSESSMENTS),
        )).all()
        records = {student_id: {} for student_id in student_ids}
        for row in rows:
            records[row.student_id][row.assessment_type] = row

    temporary = []
    for profile, user in roster:
        available = [
            assessment for assessment in ASSESSMENTS
            if _percent(records.get(profile.user_id, {}).get(assessment)) is not None
        ]
        temporary.append((profile, user, available))

    raw_scores: dict[uuid.UUID, float | None] = {}
    weights = _weights()
    for profile, _user, available in temporary:
        parts = records.get(profile.user_id, {})
        total_weight = sum(weights[item] for item in available)
        raw_scores[profile.user_id] = (
            sum(_percent(parts[item]) * weights[item] / total_weight for item in available)
            if available and total_weight > 0 else None
        )
    ranked = sorted(
        [
            (profile, raw_scores[profile.user_id])
            for profile, _user, _available in temporary
            if raw_scores[profile.user_id] is not None
        ],
        key=lambda pair: (-pair[1], pair[0].roll_number.upper(), str(pair[0].user_id)),
    )
    rank_by_student = {profile.user_id: index for index, (profile, _) in enumerate(ranked, start=1)}
    quantile = get_settings().critical_quantile
    if not 0 <= quantile <= 1:
        raise ValueError("CRITICAL_QUANTILE must be between 0 and 1")
    bottom_count = math.ceil(len(roster) * quantile)
    bottom_start_rank = len(roster) - bottom_count + 1 if bottom_count else len(roster) + 1

    current_rows = db.scalars(select(StudentClassification).where(
        StudentClassification.classroom_id == room.id,
        StudentClassification.is_current.is_(True),
    ).with_for_update()).all()
    for old in current_rows:
        old.is_current = False
    db.flush()

    snapshots = []
    for profile, user, available in temporary:
        rank = rank_by_student.get(profile.user_id)
        in_bottom = rank is not None and rank >= bottom_start_rank
        output = _one_student(
            student_id=profile.user_id, full_name=user.full_name, roll_number=profile.roll_number,
            record_map=records.get(profile.user_id, {}), subject=subject,
            cohort_size=len(roster), rank=rank, in_bottom_quantile=in_bottom,
        )
        row = StudentClassification(
            student_id=profile.user_id, classroom_id=room.id, term=term.name,
            score=Decimal(str(output["score"])) if output["score"] is not None else None,
            band=output["band"], rank=rank, cohort_size=len(roster),
            contributions=output["contributions"], is_current=True,
        )
        db.add(row)
        output["classification_id"] = None
        snapshots.append((row, output))
    db.commit()
    for row, output in snapshots:
        db.refresh(row)
        output["classification_id"] = str(row.id)
        output["computed_at"] = row.computed_at.isoformat() if row.computed_at else None
    distribution = {band.value: 0 for band in ClassificationBand}
    for _, output in snapshots:
        distribution[output["band"].value] += 1
    return {
        "classroom_id": str(room.id), "term": term.name, "cohort_size": len(roster),
        "distribution": distribution, "students": [output for _, output in snapshots],
    }


def current_classifications(db: Session, classroom_id: uuid.UUID) -> list[StudentClassification]:
    rows = db.scalars(select(StudentClassification).where(
        StudentClassification.classroom_id == classroom_id,
        StudentClassification.is_current.is_(True),
    )).all()
    return sorted(rows, key=lambda row: (row.rank is None, row.rank or 0, str(row.student_id)))


def current_classification_summaries(
    db: Session, *, student_ids: list[uuid.UUID], term_names: set[str],
) -> dict[tuple[uuid.UUID, str], dict]:
    """Aggregate current classroom classifications for dashboard badges.

    The overview page and the classroom Cohort tab must speak the same
    language. When a classroom has a current classification snapshot, that
    snapshot wins over the older attention-risk flag. With several active
    classrooms the worst band is shown, and its evidence lines are combined.
    """
    if not student_ids or not term_names:
        return {}
    rows = db.execute(
        select(StudentClassification, Subject.subject_code, Subject.subject_name)
        .join(Classroom, Classroom.id == StudentClassification.classroom_id)
        .join(Subject, Subject.id == Classroom.subject_id)
        .where(
            StudentClassification.student_id.in_(student_ids),
            StudentClassification.term.in_(term_names),
            StudentClassification.is_current.is_(True),
            Classroom.archived_at.is_(None),
        )
    ).all()
    return summarise_classification_rows(rows)


def summarise_classification_rows(rows) -> dict[tuple[uuid.UUID, str], dict]:
    """Pure aggregation of classification rows for dashboard badges."""
    grouped: dict[tuple[uuid.UUID, str], list[tuple[StudentClassification, str, str]]] = {}
    for row, subject_code, subject_name in rows:
        grouped.setdefault((row.student_id, row.term), []).append(
            (row, subject_code, subject_name)
        )

    def severity(band: ClassificationBand) -> int:
        if band is ClassificationBand.CRITICAL:
            return 0
        if band is ClassificationBand.WATCH:
            return 1
        if band is ClassificationBand.REGULAR:
            return 2
        return 3

    summaries: dict[tuple[uuid.UUID, str], dict] = {}
    for key, items in grouped.items():
        items.sort(key=lambda item: (severity(item[0].band), item[0].rank or 0))
        worst_rank = severity(items[0][0].band)
        worst_items = [item for item in items if severity(item[0].band) == worst_rank]
        worst_band = worst_items[0][0].band
        scores = [
            float(row.score) for row, _code, _name in worst_items
            if row.score is not None
        ]
        reasons: list[str] = []
        for row, subject_code, _subject_name in items:
            evidence = row.contributions if isinstance(row.contributions, dict) else {}
            reason = str(evidence.get("reason") or "").strip()
            if not reason:
                continue
            prefix = f"{subject_code}: " if len(items) > 1 and subject_code else ""
            reasons.append(prefix + reason)
        computed = [row.computed_at for row, _code, _name in items if row.computed_at]
        summaries[key] = {
            "level": worst_band.value,
            "score": min(scores) if scores else None,
            "reasons": reasons,
            "computed_at": max(computed) if computed else None,
            "classroom_count": len(items),
        }
    return summaries


def recompute_imported_records(
    db: Session, *, student_ids: set[uuid.UUID], subject_ids: set[uuid.UUID], term_name: str,
) -> int:
    """Refresh rooms whose enrolled students and subject were changed by a marks import."""
    if not student_ids or not subject_ids:
        return 0
    room_ids = db.scalars(
        select(Classroom.id).join(AcademicTerm, AcademicTerm.id == Classroom.term_id)
        .join(ClassroomEnrollment, ClassroomEnrollment.classroom_id == Classroom.id)
        .where(
            Classroom.archived_at.is_(None), AcademicTerm.name == term_name,
            Classroom.subject_id.in_(subject_ids),
            ClassroomEnrollment.student_id.in_(student_ids),
        ).distinct()
    ).all()
    for room_id in room_ids:
        recompute_classroom(db, room_id)
    return len(room_ids)


def recompute_classroom_for_test(db: Session, test: PeriodicTest) -> None:
    if test.classroom_id is not None:
        recompute_classroom(db, test.classroom_id)
