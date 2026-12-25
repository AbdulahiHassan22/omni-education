from decimal import Decimal
import uuid

from django.contrib.auth.models import AbstractUser
from django.core.validators import (
    FileExtensionValidator,
    MaxValueValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import models

from .storage import PrivateAdmissionStorage


class Tenant(models.Model):
    SCHOOL = "school"
    UNIVERSITY = "university"
    MODES = [(SCHOOL, "School"), (UNIVERSITY, "University")]

    name = models.CharField(max_length=180)
    slug = models.SlugField(unique=True)
    mode = models.CharField(max_length=20, choices=MODES)
    logo_url = models.URLField(blank=True)
    logo_image = models.FileField(upload_to="tenant-logos/", blank=True)
    primary_color = models.CharField(
        max_length=7,
        default="#00BFFF",
        validators=[RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Enter a six-digit hex color.")],
    )
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=32, blank=True)
    address = models.TextField(blank=True)
    plan = models.ForeignKey(
        "Plan", null=True, blank=True, on_delete=models.SET_NULL, related_name="tenants"
    )
    grading_scale_json = models.JSONField(default=dict, blank=True)
    settings = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Plan(models.Model):
    code = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    monthly_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    max_students = models.PositiveIntegerField(null=True, blank=True)
    max_staff = models.PositiveIntegerField(null=True, blank=True)
    features = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class TenantDomain(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="domains")
    domain = models.CharField(max_length=253, unique=True)
    is_primary = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        self.domain = self.domain.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.domain


class Person(models.Model):
    GENDERS = [("female", "Female"), ("male", "Male"), ("other", "Other"), ("unspecified", "Unspecified")]

    tenant = models.ForeignKey(
        Tenant, null=True, blank=True, on_delete=models.CASCADE, related_name="people"
    )
    full_name = models.CharField(max_length=180)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, choices=GENDERS, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    email = models.EmailField(blank=True)
    first_name = models.CharField(max_length=80, blank=True)
    middle_name = models.CharField(max_length=80, blank=True)
    last_name = models.CharField(max_length=80, blank=True)
    address = models.TextField(blank=True)
    emergency_contact_name = models.CharField(max_length=180, blank=True)
    emergency_contact_phone = models.CharField(max_length=32, blank=True)
    photo = models.URLField(blank=True)
    profile_picture = models.FileField(
        upload_to="pupil-profile-pictures/%Y/%m/",
        blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.full_name


class User(AbstractUser):
    PLATFORM_ADMIN = "platform_admin"
    INSTITUTION_ADMIN = "institution_admin"
    FINANCE_OFFICER = "finance_officer"
    PRINCIPAL = "principal"
    TEACHER = "teacher"
    CLASS_TEACHER = "class_teacher"
    SUBJECT_TEACHER = "subject_teacher"
    GUARDIAN_ROLE = "guardian"
    PUPIL = "pupil"
    DEAN = "dean"
    DEPT_HEAD = "dept_head"
    LECTURER = "lecturer"
    ADVISER = "adviser"
    UNI_STUDENT = "uni_student"
    STUDENT = PUPIL
    FINANCE = FINANCE_OFFICER
    GUARDIAN = GUARDIAN_ROLE
    ROLES = [
        (PLATFORM_ADMIN, "Platform administrator"),
        (INSTITUTION_ADMIN, "Institution administrator"),
        (FINANCE_OFFICER, "Finance officer"),
        (PRINCIPAL, "Principal"),
        (TEACHER, "Teacher"),
        (GUARDIAN_ROLE, "Guardian"),
        (PUPIL, "Pupil"),
        (DEAN, "Dean"),
        (DEPT_HEAD, "Department head"),
        (LECTURER, "Lecturer"),
        (ADVISER, "Academic adviser"),
        (UNI_STUDENT, "University student"),
    ]

    person = models.OneToOneField(
        Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="user"
    )
    additional_roles = models.ManyToManyField(
        "Role", blank=True, related_name="users"
    )
    tenant = models.ForeignKey(
        Tenant, null=True, blank=True, on_delete=models.CASCADE, related_name="users"
    )
    role = models.CharField(max_length=30, choices=ROLES, default=STUDENT)

    def has_role(self, role_code):
        if self.role == role_code or self.additional_roles.filter(code=role_code).exists():
            return True
        return (
            self.role == self.TEACHER
            and role_code in {self.CLASS_TEACHER, self.SUBJECT_TEACHER}
            and role_code in self.role_codes
        )

    @property
    def role_codes(self):
        codes = {self.role, *self.additional_roles.values_list("code", flat=True)}
        if self.role != self.TEACHER or not self.tenant_id or not self.person_id:
            return codes

        staff_id = Staff.objects.filter(
            tenant_id=self.tenant_id, person_id=self.person_id
        ).values_list("pk", flat=True).first()
        if staff_id is None:
            return codes

        from schools.models import ClassAssignment, ClassSection

        if ClassSection.objects.filter(
            tenant_id=self.tenant_id, homeroom_teacher_id=staff_id
        ).exists():
            codes.add(self.CLASS_TEACHER)
        if ClassAssignment.objects.filter(
            tenant_id=self.tenant_id, teacher_id=staff_id
        ).exists():
            codes.add(self.SUBJECT_TEACHER)
        return codes

    def clean(self):
        super().clean()
        if self.role == self.PLATFORM_ADMIN and self.tenant_id:
            from django.core.exceptions import ValidationError

            raise ValidationError({"tenant": "Platform administrators must not belong to an institution."})
        if self.person_id and self.tenant_id and self.person.tenant_id != self.tenant_id:
            from django.core.exceptions import ValidationError

            raise ValidationError({"person": "The person and account must belong to the same institution."})


class Role(models.Model):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=100)
    permissions = models.ManyToManyField("core.Permission", blank=True, related_name="roles")
    is_system_role = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Permission(models.Model):
    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Staff(models.Model):
    person = models.OneToOneField(Person, on_delete=models.CASCADE, related_name="staff_profile")
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="staff")
    employee_id = models.CharField(max_length=40)
    job_title = models.CharField(max_length=120, blank=True)
    hire_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "employee_id"], name="unique_tenant_employee_id")
        ]


class Guardian(models.Model):
    person = models.OneToOneField(Person, on_delete=models.CASCADE, related_name="guardian_profile")
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="guardians")
    occupation = models.CharField(max_length=120, blank=True)


class Application(models.Model):
    NEW = "new"
    TRANSFER = "transfer"
    ADMISSION_TYPES = [
        (NEW, "New pupil"),
        (TRANSFER, "Transfer pupil"),
    ]
    PENDING = "pending"
    OFFERED = "offered"
    ACCEPTED = "accepted"
    APPROVED = "approved"
    REJECTED = "rejected"
    STATUSES = [
        (PENDING, "Pending"),
        (OFFERED, "Offered"),
        (ACCEPTED, "Accepted"),
        (APPROVED, "Approved"),
        (REJECTED, "Rejected"),
    ]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="applications")
    submitted_by = models.ForeignKey(
        "User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="submitted_applications",
    )
    applicant_name = models.CharField(max_length=180)
    first_name = models.CharField(max_length=80, blank=True)
    middle_name = models.CharField(max_length=80, blank=True)
    last_name = models.CharField(max_length=80, blank=True)
    email = models.EmailField(blank=True)
    applicant_phone = models.CharField(max_length=32, blank=True)
    father_name = models.CharField(max_length=180, blank=True)
    father_phone = models.CharField(max_length=32, blank=True)
    mother_name = models.CharField(max_length=180, blank=True)
    mother_phone = models.CharField(max_length=32, blank=True)
    guardian_name = models.CharField(max_length=180, blank=True)
    guardian_email = models.EmailField(blank=True)
    guardian_phone = models.CharField(max_length=32, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, blank=True)
    mode = models.CharField(max_length=20, choices=Tenant.MODES)
    admission_type = models.CharField(
        max_length=12, choices=ADMISSION_TYPES, default=NEW
    )
    profile_picture = models.FileField(
        upload_to="admission-profile-pictures/%Y/%m/",
        blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    transfer_letter = models.FileField(
        upload_to="admission-transfer-letters/%Y/%m/",
        blank=True,
        validators=[FileExtensionValidator(["pdf", "doc", "docx", "jpg", "jpeg", "png"])],
    )
    admission_photo = models.FileField(
        storage=PrivateAdmissionStorage(), upload_to="photos/%Y/%m/", blank=True
    )
    high_school_certificate = models.FileField(
        storage=PrivateAdmissionStorage(), upload_to="certificates/%Y/%m/", blank=True
    )
    high_school_transcript = models.FileField(
        storage=PrivateAdmissionStorage(), upload_to="transcripts/%Y/%m/", blank=True
    )
    requested_level = models.CharField(max_length=120, blank=True)
    supporting_docs = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default=PENDING)
    notes = models.TextField(blank=True)
    review_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def applicant_email(self):
        return self.email

    @property
    def target_grade_or_program(self):
        return self.requested_level


class Student(models.Model):
    ACTIVE = "active"
    GRADUATED = "graduated"
    TRANSFERRED = "transferred"
    WITHDRAWN = "withdrawn"
    PROBATION = "probation"
    INACTIVE = "inactive"
    STATUSES = [
        (ACTIVE, "Active"),
        (GRADUATED, "Graduated"),
        (TRANSFERRED, "Transferred"),
        (WITHDRAWN, "Withdrawn"),
        (PROBATION, "Probation"),
        (INACTIVE, "Inactive"),
    ]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="students")
    person = models.OneToOneField(
        Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="student_profile"
    )
    user = models.OneToOneField(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="student_profile"
    )
    student_id = models.CharField(max_length=40)
    full_name = models.CharField(max_length=180)
    email = models.EmailField(blank=True)
    mode = models.CharField(max_length=20, choices=Tenant.MODES)
    status = models.CharField(max_length=20, choices=STATUSES, default=ACTIVE)
    level = models.CharField(max_length=120, blank=True)
    program_code = models.CharField(max_length=40, blank=True)
    admission_date = models.DateField(null=True, blank=True)
    guardian = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="linked_children"
    )
    enrollment_history = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "student_id"], name="unique_tenant_student_id")
        ]

    def clean(self):
        super().clean()
        if self.person_id and self.person.tenant_id != self.tenant_id:
            from django.core.exceptions import ValidationError

            raise ValidationError({"person": "The student and person must belong to the same institution."})
        if self.user_id and self.user.tenant_id != self.tenant_id:
            from django.core.exceptions import ValidationError

            raise ValidationError({"user": "The student account must belong to the same institution."})


class GuardianLink(models.Model):
    guardian = models.ForeignKey(Guardian, on_delete=models.CASCADE, related_name="student_links")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="guardian_links")
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="guardian_links")
    relationship = models.CharField(max_length=60, blank=True)
    is_primary = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["guardian", "student"], name="unique_guardian_student_link")
        ]


class Enrollment(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="enrollments")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="enrollments")
    academic_period = models.ForeignKey(
        "AcademicPeriod", on_delete=models.CASCADE, related_name="enrollments"
    )
    status = models.CharField(max_length=30, default="enrolled")
    enrolled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "academic_period"], name="unique_student_period_enrollment"
            )
        ]


class AcademicPeriod(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="periods")
    mode = models.CharField(max_length=20, choices=Tenant.MODES)
    name = models.CharField(max_length=120)
    academic_year = models.CharField(max_length=40, blank=True)
    starts_on = models.DateField()
    ends_on = models.DateField()
    is_current = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)


class Notification(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="notifications")
    recipient_user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="notifications"
    )
    title = models.CharField(max_length=180)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Document(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="documents")
    owner_student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name="documents"
    )
    doc_type = models.CharField(max_length=60)
    title = models.CharField(max_length=180)
    file = models.FileField(upload_to="student-documents/%Y/%m/")
    uploaded_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="uploaded_documents"
    )
    created_at = models.DateTimeField(auto_now_add=True)


class Course(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="courses")
    code = models.CharField(max_length=30)
    title = models.CharField(max_length=180)
    mode = models.CharField(max_length=20, choices=Tenant.MODES)
    credits = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)]
    )
    capacity = models.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(1)]
    )
    day_of_week = models.PositiveSmallIntegerField(null=True, blank=True)
    starts_at = models.TimeField(null=True, blank=True)
    ends_at = models.TimeField(null=True, blank=True)
    prerequisites = models.ManyToManyField("self", symmetrical=False, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="unique_tenant_course_code")
        ]

    def clean(self):
        if self.day_of_week is not None and self.day_of_week > 6:
            from django.core.exceptions import ValidationError

            raise ValidationError({"day_of_week": "Use a weekday value from 0 to 6."})
        if self.starts_at and self.ends_at and self.starts_at >= self.ends_at:
            from django.core.exceptions import ValidationError

            raise ValidationError({"ends_at": "Must be later than the course start time."})


class Registration(models.Model):
    REGISTERED = "registered"
    DROPPED = "dropped"
    STATUSES = [(REGISTERED, "Registered"), (DROPPED, "Dropped")]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="registrations")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="registrations")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="registrations")
    period = models.ForeignKey(AcademicPeriod, on_delete=models.CASCADE, related_name="registrations")
    status = models.CharField(max_length=20, choices=STATUSES, default=REGISTERED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "course", "period"], name="unique_student_course_period"
            )
        ]


class Attendance(models.Model):
    PRESENT = "present"
    ABSENT = "absent"
    LATE = "late"
    STATUSES = [(PRESENT, "Present"), (ABSENT, "Absent"), (LATE, "Late")]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="attendance")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendance")
    period = models.ForeignKey(AcademicPeriod, on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUSES)
    reason = models.CharField(max_length=240, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "period", "date"], name="unique_student_daily_attendance"
            )
        ]


class Grade(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="grades")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="grades")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="grades")
    period = models.ForeignKey(AcademicPeriod, on_delete=models.CASCADE, related_name="grades")
    title = models.CharField(max_length=140)
    score = models.DecimalField(
        max_digits=6, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    max_score = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=Decimal("100"),
        validators=[MinValueValidator(Decimal("1"))],
    )
    weight = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("100"),
        validators=[
            MinValueValidator(Decimal("0.01")),
            MaxValueValidator(Decimal("100")),
        ],
    )
    approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def percentage(self):
        return (self.score / self.max_score * 100).quantize(Decimal("0.01"))


class FeePlan(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="fee_plans")
    academic_period = models.ForeignKey(
        AcademicPeriod, null=True, blank=True, on_delete=models.SET_NULL, related_name="fee_plans"
    )
    mode = models.CharField(max_length=20, choices=Tenant.MODES)
    name = models.CharField(max_length=140)
    target_level_or_program = models.CharField(max_length=120, blank=True)
    amount = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )


class Invoice(models.Model):
    UNPAID = "unpaid"
    PARTIAL = "partial"
    PAID = "paid"
    STATUSES = [(UNPAID, "Unpaid"), (PARTIAL, "Partial"), (PAID, "Paid")]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="invoices")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="invoices")
    fee_plan = models.ForeignKey(FeePlan, null=True, blank=True, on_delete=models.SET_NULL)
    academic_period = models.ForeignKey(
        AcademicPeriod, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoices"
    )
    description = models.CharField(max_length=180)
    amount = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    gross_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    net_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default=UNPAID)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def amount_paid(self):
        paid = self.payments.aggregate(total=models.Sum("amount"))["total"]
        return paid or Decimal("0.00")

    @property
    def balance(self):
        return (self.net_amount if self.net_amount is not None else self.amount) - self.amount_paid

    def save(self, *args, **kwargs):
        if self.gross_amount is None:
            self.gross_amount = self.amount
        if self.net_amount is None:
            self.net_amount = self.amount - self.discount_amount
        super().save(*args, **kwargs)


class Payment(models.Model):
    METHODS = [
        ("cash", "Cash"),
        ("bank_transfer", "Bank transfer"),
        ("mobile_money", "Mobile money"),
        ("mock", "Mock payment"),
    ]

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="payments")
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    reference = models.CharField(max_length=80, blank=True)
    payment_method = models.CharField(max_length=30, choices=METHODS, default="mock")
    receipt_no = models.CharField(max_length=40, unique=True, default=uuid.uuid4)
    received_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="received_payments"
    )
    created_at = models.DateTimeField(auto_now_add=True)


class AuditEvent(models.Model):
    tenant = models.ForeignKey(Tenant, null=True, on_delete=models.CASCADE, related_name="audit_events")
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    actor_user = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_records",
    )
    action = models.CharField(max_length=100)
    entity = models.CharField(max_length=80)
    entity_id = models.PositiveIntegerField(null=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def timestamp(self):
        return self.created_at

    def save(self, *args, **kwargs):
        if self.actor_user_id is None and self.actor_id is not None:
            self.actor_user_id = self.actor_id
        super().save(*args, **kwargs)
