from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from core.models import AcademicPeriod, Staff, Student, Tenant, User


class GradeLevel(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="grade_levels")
    name = models.CharField(max_length=100)
    sequence_order = models.PositiveSmallIntegerField()
    is_final_grade = models.BooleanField(default=False)

    class Meta:
        ordering = ["sequence_order"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "name"], name="unique_tenant_grade_name"),
            models.UniqueConstraint(
                fields=["tenant", "sequence_order"], name="unique_tenant_grade_order"
            ),
        ]

    def __str__(self):
        return self.name


class ClassSection(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="class_sections")
    grade_level = models.ForeignKey(GradeLevel, on_delete=models.PROTECT, related_name="sections")
    academic_year = models.CharField(max_length=40)
    name = models.CharField(max_length=100, blank=True)
    homeroom_teacher = models.ForeignKey(
        Staff, null=True, blank=True, on_delete=models.SET_NULL, related_name="homeroom_sections"
    )
    capacity = models.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(1)]
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "academic_year", "grade_level", "name"],
                name="unique_tenant_year_class_section",
            )
        ]


class PupilClassPlacement(models.Model):
    ACTIVE = "active"
    COMPLETED = "completed"
    TRANSFERRED = "transferred"
    STATUSES = [
        (ACTIVE, "Active"),
        (COMPLETED, "Completed"),
        (TRANSFERRED, "Transferred"),
    ]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="class_placements")
    pupil = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="class_placements")
    class_section = models.ForeignKey(
        ClassSection, on_delete=models.PROTECT, related_name="pupil_placements"
    )
    academic_year = models.CharField(max_length=40)
    started_on = models.DateField(default=timezone.localdate)
    ended_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default=ACTIVE)

    class Meta:
        ordering = ["-academic_year", "pupil__full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["pupil", "academic_year"],
                name="unique_pupil_class_placement_year",
            )
        ]

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.pupil_id and self.pupil.tenant_id != self.tenant_id:
            raise ValidationError({"pupil": "Pupil must belong to this institution."})
        if self.pupil_id and self.pupil.mode != Tenant.SCHOOL:
            raise ValidationError({"pupil": "Only school pupils can be placed in a class."})
        if self.class_section_id and self.class_section.tenant_id != self.tenant_id:
            raise ValidationError({"class_section": "Class must belong to this institution."})
        if self.class_section_id and self.class_section.academic_year != self.academic_year:
            raise ValidationError({"academic_year": "Placement year must match the class section year."})
        if self.ended_on and self.ended_on < self.started_on:
            raise ValidationError({"ended_on": "End date cannot be before the placement start date."})


class Subject(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="school_subjects")
    code = models.CharField(max_length=30)
    name = models.CharField(max_length=140)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="unique_tenant_subject_code")
        ]

    def __str__(self):
        return f"{self.code} — {self.name}"


class ClassAssignment(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="class_assignments")
    class_section = models.ForeignKey(
        ClassSection, on_delete=models.CASCADE, related_name="assignments"
    )
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="assignments")
    teacher = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name="school_assignments")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["class_section", "subject"], name="unique_section_subject_assignment"
            )
        ]


class TimetablePeriod(models.Model):
    tenant = models.ForeignKey(
        Tenant, on_delete=models.CASCADE, related_name="timetable_periods"
    )
    name = models.CharField(max_length=80)
    period_index = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1)]
    )
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        ordering = ["period_index"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "period_index"],
                name="unique_tenant_timetable_period_index",
            ),
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="timetable_period_end_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.period_index}. {self.name}"


class SchoolTimetable(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="school_timetables")
    class_section = models.ForeignKey(
        ClassSection, on_delete=models.CASCADE, related_name="timetable"
    )
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="timetable")
    teacher = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name="school_timetable")
    school_period = models.ForeignKey(
        TimetablePeriod,
        on_delete=models.PROTECT,
        related_name="lessons",
    )
    day_of_week = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(6)]
    )
    room = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ["day_of_week", "school_period__period_index"]


class PupilAttendance(models.Model):
    PRESENT = "present"
    ABSENT = "absent"
    LATE = "late"
    EXCUSED = "excused"
    STATUSES = [
        (PRESENT, "Present"),
        (ABSENT, "Absent"),
        (LATE, "Late"),
        (EXCUSED, "Excused"),
    ]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="pupil_attendance")
    pupil = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="school_attendance")
    class_section = models.ForeignKey(
        ClassSection, on_delete=models.CASCADE, related_name="attendance_records"
    )
    academic_period = models.ForeignKey(
        AcademicPeriod,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="school_attendance",
    )
    date = models.DateField()
    subject = models.ForeignKey(
        Subject, null=True, blank=True, on_delete=models.SET_NULL, related_name="attendance_records"
    )
    status = models.CharField(max_length=12, choices=STATUSES)
    reason = models.CharField(max_length=240, blank=True)
    recorded_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="recorded_attendance"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["pupil", "class_section", "date"],
                condition=models.Q(subject__isnull=True),
                name="unique_daily_roll_call",
            ),
            models.UniqueConstraint(
                fields=["pupil", "class_section", "date", "subject"],
                condition=models.Q(subject__isnull=False),
                name="unique_subject_lesson_attendance",
            ),
        ]


class SchoolAssessment(models.Model):
    HOMEWORK = "homework"
    QUIZ = "quiz"
    EXAM = "exam"
    CATEGORIES = [(HOMEWORK, "Homework"), (QUIZ, "Quiz"), (EXAM, "Exam")]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="school_assessments")
    class_section = models.ForeignKey(
        ClassSection, on_delete=models.CASCADE, related_name="assessments"
    )
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="assessments")
    academic_period = models.ForeignKey(
        AcademicPeriod, on_delete=models.CASCADE, related_name="school_assessments"
    )
    title = models.CharField(max_length=160)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    max_score = models.DecimalField(
        max_digits=7, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    weight_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(Decimal("100"))],
    )
    created_by = models.ForeignKey(
        Staff, null=True, blank=True, on_delete=models.SET_NULL, related_name="school_assessments"
    )


class SchoolMark(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="school_marks")
    assessment = models.ForeignKey(
        SchoolAssessment, on_delete=models.CASCADE, related_name="marks"
    )
    pupil = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="school_marks")
    score = models.DecimalField(max_digits=7, decimal_places=2, validators=[MinValueValidator(0)])
    remarks = models.CharField(max_length=240, blank=True)
    entered_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="entered_school_marks"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["assessment", "pupil"], name="unique_pupil_assessment_mark"
            )
        ]

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.assessment_id and self.score > self.assessment.max_score:
            raise ValidationError({"score": "Score cannot exceed the assessment maximum."})


class TermResult(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="term_results")
    pupil = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="term_results")
    class_section = models.ForeignKey(
        ClassSection, on_delete=models.CASCADE, related_name="term_results"
    )
    academic_period = models.ForeignKey(
        AcademicPeriod, on_delete=models.CASCADE, related_name="term_results"
    )
    subject_scores_json = models.JSONField(default=dict, blank=True)
    total_average = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    grade_letter = models.CharField(max_length=4, blank=True)
    class_rank = models.PositiveIntegerField(null=True, blank=True)
    attendance_summary_json = models.JSONField(default=dict, blank=True)
    homeroom_remarks = models.TextField(blank=True)
    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["pupil", "class_section", "academic_period"],
                name="unique_pupil_term_result",
            )
        ]


class PromotionDecision(models.Model):
    PROMOTED = "promoted"
    REPEATED = "repeated"
    GRADUATED = "graduated"
    TRANSFERRED = "transferred"
    DECISIONS = [
        (PROMOTED, "Promoted"),
        (REPEATED, "Repeated"),
        (GRADUATED, "Graduated"),
        (TRANSFERRED, "Transferred"),
    ]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="promotion_decisions")
    pupil = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="promotion_decisions")
    academic_year = models.CharField(max_length=40)
    from_grade = models.ForeignKey(
        GradeLevel, on_delete=models.PROTECT, related_name="promotion_sources"
    )
    to_grade = models.ForeignKey(
        GradeLevel, null=True, blank=True, on_delete=models.PROTECT, related_name="promotion_targets"
    )
    decision = models.CharField(max_length=20, choices=DECISIONS)
    decided_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="promotion_decisions"
    )
    decided_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.pupil_id and self.pupil.mode != Tenant.SCHOOL:
            raise ValidationError({"pupil": "Only school pupils can receive school promotion decisions."})
        if self.decision == self.PROMOTED and self.from_grade_id and self.to_grade_id:
            results = TermResult.objects.filter(
                tenant_id=self.tenant_id,
                pupil_id=self.pupil_id,
                class_section__grade_level_id=self.from_grade_id,
                academic_period__academic_year=self.academic_year,
            )
            if not results.exists() or results.exclude(is_published=True).exists():
                raise ValidationError("All term results must be finalized and published before promotion.")
