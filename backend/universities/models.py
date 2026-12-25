from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from core.models import AcademicPeriod, Staff, Student, Tenant


class Faculty(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="faculties")
    code = models.CharField(max_length=30)
    name = models.CharField(max_length=160)
    dean = models.ForeignKey(
        Staff, null=True, blank=True, on_delete=models.SET_NULL, related_name="dean_faculties"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="unique_tenant_faculty_code")
        ]


class Department(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="departments")
    faculty = models.ForeignKey(Faculty, on_delete=models.CASCADE, related_name="departments")
    code = models.CharField(max_length=30)
    name = models.CharField(max_length=160)
    head = models.ForeignKey(
        Staff, null=True, blank=True, on_delete=models.SET_NULL, related_name="headed_departments"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "code"], name="unique_tenant_department_code"
            )
        ]


class Program(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="programs")
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="programs")
    code = models.CharField(max_length=30)
    name = models.CharField(max_length=180)
    degree_type = models.CharField(max_length=80, blank=True)
    total_required_credits = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1)]
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="unique_tenant_program_code")
        ]


class Curriculum(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="curricula")
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name="curricula")
    version_year = models.PositiveSmallIntegerField()
    is_active = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["program", "version_year"], name="unique_program_curriculum_version"
            )
        ]


class Course(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="university_courses")
    department = models.ForeignKey(
        Department, on_delete=models.CASCADE, related_name="courses"
    )
    code = models.CharField(max_length=30)
    title = models.CharField(max_length=180)
    credit_hours = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    description = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "code"], name="unique_tenant_university_course_code"
            )
        ]


class CoursePrerequisite(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="course_prerequisites")
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="course_prerequisites"
    )
    prerequisite_course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="required_for_courses"
    )
    min_grade_point = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=Decimal("2.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("4"))],
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["course", "prerequisite_course"],
                name="unique_university_course_prerequisite",
            )
        ]


class Semester(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="semesters")
    academic_period = models.OneToOneField(
        AcademicPeriod, on_delete=models.CASCADE, related_name="university_semester"
    )
    registration_open = models.DateTimeField()
    add_drop_deadline = models.DateTimeField()
    min_credits = models.PositiveSmallIntegerField(default=1)
    max_credits = models.PositiveSmallIntegerField(default=18)


class CourseOffering(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="course_offerings")
    semester = models.ForeignKey(Semester, on_delete=models.CASCADE, related_name="offerings")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="offerings")
    section_code = models.CharField(max_length=30)
    lecturer = models.ForeignKey(
        Staff, null=True, blank=True, on_delete=models.SET_NULL, related_name="course_offerings"
    )
    capacity = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    day_of_week = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(6)]
    )
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    room = models.CharField(max_length=80, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["semester", "course", "section_code"],
                name="unique_semester_course_offering",
            )
        ]


class CourseRegistration(models.Model):
    PENDING_ADVISER = "pending_adviser"
    REGISTERED = "registered"
    DROPPED = "dropped"
    COMPLETED = "completed"
    STATUSES = [
        (PENDING_ADVISER, "Pending adviser"),
        (REGISTERED, "Registered"),
        (DROPPED, "Dropped"),
        (COMPLETED, "Completed"),
    ]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="course_registrations")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="course_registrations")
    course_offering = models.ForeignKey(
        CourseOffering, on_delete=models.CASCADE, related_name="registrations"
    )
    semester = models.ForeignKey(Semester, on_delete=models.CASCADE, related_name="registrations")
    status = models.CharField(max_length=30, choices=STATUSES, default=PENDING_ADVISER)
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "semester", "course_offering"],
                name="unique_student_semester_offering",
            )
        ]


class UniversityAssessment(models.Model):
    tenant = models.ForeignKey(
        Tenant, on_delete=models.CASCADE, related_name="university_assessments"
    )
    course_offering = models.ForeignKey(
        CourseOffering, on_delete=models.CASCADE, related_name="assessments"
    )
    title = models.CharField(max_length=160)
    max_score = models.DecimalField(
        max_digits=7, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    weight_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(Decimal("100"))],
    )


class UniversityGrade(models.Model):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    STATUSES = [(DRAFT, "Draft"), (SUBMITTED, "Submitted"), (APPROVED, "Approved")]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="university_grades")
    registration = models.OneToOneField(
        CourseRegistration, on_delete=models.CASCADE, related_name="grade"
    )
    assessment_scores_json = models.JSONField(default=dict, blank=True)
    total_score = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    letter_grade = models.CharField(max_length=4, blank=True)
    grade_point = models.DecimalField(
        max_digits=4, decimal_places=2, null=True, blank=True
    )
    status = models.CharField(max_length=20, choices=STATUSES, default=DRAFT)
    submitted_by = models.ForeignKey(
        Staff, null=True, blank=True, on_delete=models.SET_NULL, related_name="submitted_grades"
    )


class GradeApproval(models.Model):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    STATUSES = [(PENDING, "Pending"), (APPROVED, "Approved"), (REJECTED, "Rejected")]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="grade_approvals")
    course_offering = models.ForeignKey(
        CourseOffering, on_delete=models.CASCADE, related_name="grade_approvals"
    )
    approved_by = models.ForeignKey(
        Staff, null=True, blank=True, on_delete=models.SET_NULL, related_name="grade_approvals"
    )
    status = models.CharField(max_length=20, choices=STATUSES, default=PENDING)
    comments = models.TextField(blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)


class TranscriptEntry(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="transcript_entries")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="transcript_entries")
    semester = models.ForeignKey(Semester, on_delete=models.CASCADE, related_name="transcript_entries")
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="transcript_entries")
    credit_hours = models.PositiveSmallIntegerField()
    letter_grade = models.CharField(max_length=4)
    grade_point = models.DecimalField(max_digits=4, decimal_places=2)
    is_locked = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "semester", "course"], name="unique_student_transcript_course"
            )
        ]


class GraduationClearance(models.Model):
    PENDING = "pending"
    ELIGIBLE = "eligible"
    CLEARED = "cleared"
    STATUSES = [(PENDING, "Pending"), (ELIGIBLE, "Eligible"), (CLEARED, "Cleared")]

    tenant = models.ForeignKey(
        Tenant, on_delete=models.CASCADE, related_name="graduation_clearances"
    )
    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name="graduation_clearances"
    )
    program = models.ForeignKey(
        Program, on_delete=models.CASCADE, related_name="graduation_clearances"
    )
    total_credits_earned = models.PositiveSmallIntegerField(default=0)
    cgpa = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0"))
    academic_cleared = models.BooleanField(default=False)
    finance_cleared = models.BooleanField(default=False)
    library_cleared = models.BooleanField(default=False)
    registrar_cleared = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUSES, default=PENDING)
