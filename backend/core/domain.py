from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from django.db import models, transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from core.models import (
    AcademicPeriod,
    AuditEvent,
    Enrollment,
    FeePlan,
    Guardian,
    GuardianLink,
    Invoice,
    Notification,
    Person,
    Staff,
    Student,
    Tenant,
    User,
)
from schools import models as school_models
from universities import models as university_models


class TenantModelSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        attrs = super().validate(attrs)
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return attrs
        tenant_id = request.user.tenant_id
        instance = self.instance
        if instance and instance.tenant_id != tenant_id:
            raise PermissionDenied("Cross-tenant access is not allowed.")
        for field, value in attrs.items():
            if field == "tenant":
                raise ValidationError({"tenant": "Institution is assigned from your account."})
            values = value if isinstance(value, (list, tuple, set)) else [value]
            for related in values:
                related_tenant_id = getattr(related, "tenant_id", None)
                if related_tenant_id is not None and related_tenant_id != tenant_id:
                    raise ValidationError({field: "Related records must belong to your institution."})
        mode = getattr(request.user.tenant, "mode", None)
        submitted_mode = attrs.get("mode")
        if submitted_mode and submitted_mode != mode:
            raise ValidationError({"mode": "This endpoint does not match your institution mode."})
        return attrs


_serializer_cache = {}


def dependent_records(instance):
    dependencies = []
    for relation in instance._meta.related_objects:
        if relation.many_to_many:
            continue
        if relation.related_model.objects.filter(**{relation.field.name: instance}).exists():
            dependencies.append(str(relation.related_model._meta.verbose_name_plural))
    return dependencies


def serializer_for(model):
    if model not in _serializer_cache:
        meta = type(
            "Meta",
            (),
            {
                "model": model,
                "fields": "__all__",
                "read_only_fields": tuple(
                    ["tenant", "created_at", "enrolled_at", "registered_at"]
                    + (["mode"] if any(field.name == "mode" for field in model._meta.fields) else [])
                ),
            },
        )
        serializer_attrs = {"Meta": meta}
        if model == Staff:
            serializer_attrs["person_name"] = serializers.CharField(
                source="person.full_name", read_only=True
            )
        serializer_class = type(
            f"{model.__name__}Serializer",
            (TenantModelSerializer,),
            serializer_attrs,
        )
        _serializer_cache[model] = serializer_class
    return _serializer_cache[model]


SCHOOL_MODELS = {
    "grade-levels": school_models.GradeLevel,
    "class-sections": school_models.ClassSection,
    "class-placements": school_models.PupilClassPlacement,
    "subjects": school_models.Subject,
    "assignments": school_models.ClassAssignment,
    "timetable-periods": school_models.TimetablePeriod,
    "timetable": school_models.SchoolTimetable,
    "attendance": school_models.PupilAttendance,
    "assessments": school_models.SchoolAssessment,
    "marks": school_models.SchoolMark,
    "term-results": school_models.TermResult,
    "promotion-decisions": school_models.PromotionDecision,
}

UNIVERSITY_MODELS = {
    "faculties": university_models.Faculty,
    "departments": university_models.Department,
    "programs": university_models.Program,
    "curricula": university_models.Curriculum,
    "courses": university_models.Course,
    "prerequisites": university_models.CoursePrerequisite,
    "semesters": university_models.Semester,
    "offerings": university_models.CourseOffering,
    "registrations": university_models.CourseRegistration,
    "assessments": university_models.UniversityAssessment,
    "grades": university_models.UniversityGrade,
    "grade-approvals": university_models.GradeApproval,
    "transcripts": university_models.TranscriptEntry,
    "graduation-clearances": university_models.GraduationClearance,
}


class DomainModelViewSet(viewsets.ModelViewSet):
    model = None
    mode = None
    allowed_read_roles = ()
    allowed_write_roles = ()
    search_fields = ()
    filterset_fields = ()

    def get_serializer_class(self):
        return serializer_for(self.model)

    def check_role(self, roles):
        user = self.request.user
        if not user.is_authenticated:
            raise PermissionDenied("Authentication is required.")
        if user.has_role(User.PLATFORM_ADMIN):
            raise PermissionDenied("Platform administrators cannot view institution records.")
        if not (user.role_codes & set(roles)):
            raise PermissionDenied("Your role cannot access this operation.")
        if not user.tenant_id or user.tenant.mode != self.mode:
            raise PermissionDenied("This application mode is not available for your institution.")

    def get_queryset(self):
        self.check_role(self.allowed_read_roles)
        queryset = self.model.objects.filter(tenant_id=self.request.user.tenant_id).order_by("pk")
        return self.scope_queryset(queryset)

    def scope_queryset(self, queryset):
        return queryset

    def perform_create(self, serializer):
        self.check_role(self.allowed_write_roles)
        tenant = self.request.user.tenant
        save_kwargs = {"tenant": tenant}
        if any(field.name == "mode" for field in self.model._meta.fields):
            save_kwargs["mode"] = tenant.mode
        serializer.save(**save_kwargs)

    def perform_update(self, serializer):
        self.check_role(self.allowed_write_roles)
        if serializer.instance.tenant_id != self.request.user.tenant_id:
            raise PermissionDenied("Cross-tenant access is not allowed.")
        serializer.save()

    def perform_destroy(self, instance):
        self.check_role(self.allowed_write_roles)
        if instance.tenant_id != self.request.user.tenant_id:
            raise PermissionDenied("Cross-tenant access is not allowed.")
        dependencies = dependent_records(instance)
        if dependencies:
            raise ValidationError(
                {"detail": f"Cannot delete this record while related {', '.join(dependencies)} exist."}
            )
        try:
            instance.delete()
        except ProtectedError as error:
            raise ValidationError(
                {"detail": "This record is still referenced by other records and cannot be deleted."}
            ) from error


SCHOOL_READ = {
    User.INSTITUTION_ADMIN,
    User.PRINCIPAL,
    User.TEACHER,
    User.CLASS_TEACHER,
    User.SUBJECT_TEACHER,
    User.GUARDIAN,
    User.PUPIL,
}
SCHOOL_ADMIN = {User.INSTITUTION_ADMIN, User.PRINCIPAL}
UNIVERSITY_READ = {
    User.INSTITUTION_ADMIN,
    User.DEAN,
    User.DEPT_HEAD,
    User.LECTURER,
    User.ADVISER,
    User.UNI_STUDENT,
}
UNIVERSITY_ADMIN = {User.INSTITUTION_ADMIN, User.DEAN, User.DEPT_HEAD}


class SchoolModelViewSet(DomainModelViewSet):
    mode = Tenant.SCHOOL
    model_roles = {
        school_models.GradeLevel: (
            SCHOOL_READ,
            SCHOOL_ADMIN,
        ),
        school_models.ClassSection: (SCHOOL_READ, SCHOOL_ADMIN),
        school_models.PupilClassPlacement: (
            SCHOOL_READ,
            SCHOOL_ADMIN,
        ),
        school_models.Subject: (SCHOOL_READ, SCHOOL_ADMIN),
        school_models.ClassAssignment: (SCHOOL_READ, SCHOOL_ADMIN),
        school_models.TimetablePeriod: (SCHOOL_READ, SCHOOL_ADMIN),
        school_models.SchoolTimetable: (SCHOOL_READ, SCHOOL_ADMIN),
        school_models.PupilAttendance: (
            SCHOOL_READ,
            {User.INSTITUTION_ADMIN, User.PRINCIPAL, User.CLASS_TEACHER, User.SUBJECT_TEACHER},
        ),
        school_models.SchoolAssessment: (
            SCHOOL_READ,
            {User.INSTITUTION_ADMIN, User.PRINCIPAL, User.SUBJECT_TEACHER},
        ),
        school_models.SchoolMark: (
            SCHOOL_READ,
            {User.INSTITUTION_ADMIN, User.PRINCIPAL, User.SUBJECT_TEACHER},
        ),
        school_models.TermResult: (
            SCHOOL_READ,
            SCHOOL_ADMIN | {User.CLASS_TEACHER},
        ),
        school_models.PromotionDecision: (SCHOOL_ADMIN, SCHOOL_ADMIN),
    }

    def get_model_roles(self):
        return self.model_roles[self.model]

    def get_queryset(self):
        self.allowed_read_roles, self.allowed_write_roles = self.get_model_roles()
        return super().get_queryset()

    def check_role(self, roles):
        self.allowed_read_roles, self.allowed_write_roles = self.get_model_roles()
        super().check_role(roles)

    def scope_queryset(self, queryset):
        user = self.request.user
        if self.model == school_models.TimetablePeriod:
            return queryset
        staff = Staff.objects.filter(person__user=user, tenant_id=user.tenant_id).first()
        if user.has_role(User.GUARDIAN):
            return queryset.filter(self.guardian_scope_filter()).distinct()
        if user.has_role(User.PUPIL):
            student = Student.objects.filter(user=user, tenant_id=user.tenant_id).first()
            if student is None:
                return queryset.none()
            return self.filter_for_student(queryset, student)
        is_class_teacher = user.has_role(User.CLASS_TEACHER)
        is_subject_teacher = user.has_role(User.SUBJECT_TEACHER)
        if user.has_role(User.TEACHER) and not (is_class_teacher or is_subject_teacher):
            if staff is None:
                return queryset.none()
            if self.model == school_models.SchoolTimetable:
                return queryset.filter(teacher=staff)
            if self.model == school_models.ClassSection:
                return queryset.filter(timetable__teacher=staff).distinct()
            if self.model == school_models.Subject:
                return queryset.filter(timetable__teacher=staff).distinct()
            return queryset.none()
        if user.has_role(User.TEACHER) or is_class_teacher or is_subject_teacher:
            if staff is None or not (is_class_teacher or is_subject_teacher):
                return queryset.none()
            assignments = school_models.ClassAssignment.objects.filter(
                tenant_id=user.tenant_id, teacher=staff
            )
            assigned_sections = Q()
            if is_class_teacher:
                assigned_sections |= Q(homeroom_teacher=staff)
            if is_subject_teacher:
                assigned_sections |= Q(assignments__teacher=staff)
            assigned_sections |= Q(timetable__teacher=staff)

            if self.model == school_models.GradeLevel:
                return queryset.filter(sections__in=school_models.ClassSection.objects.filter(
                    assigned_sections
                )).distinct()
            if self.model == school_models.ClassSection:
                return queryset.filter(assigned_sections).distinct()
            if self.model == school_models.PupilClassPlacement:
                return queryset.filter(class_section__in=school_models.ClassSection.objects.filter(
                    assigned_sections
                )).distinct()
            if self.model == school_models.Subject:
                subject_assignments = Q()
                if is_subject_teacher:
                    subject_assignments |= Q(assignments__teacher=staff)
                if is_class_teacher:
                    subject_assignments |= Q(assignments__class_section__homeroom_teacher=staff)
                    subject_assignments |= Q(timetable__class_section__homeroom_teacher=staff)
                subject_assignments |= Q(timetable__teacher=staff)
                return queryset.filter(subject_assignments).distinct()
            if self.model == school_models.ClassAssignment:
                teacher_assignments = Q()
                if is_subject_teacher:
                    teacher_assignments |= Q(teacher=staff)
                if is_class_teacher:
                    teacher_assignments |= Q(class_section__homeroom_teacher=staff)
                return queryset.filter(teacher_assignments).distinct()
            if self.model == school_models.SchoolTimetable:
                return queryset.filter(teacher=staff)
            if self.model == school_models.PupilAttendance:
                attendance_scope = Q()
                if is_subject_teacher:
                    attendance_scope |= Q(
                        class_section__assignments__teacher=staff,
                        subject__in=assignments.values("subject"),
                    )
                if is_class_teacher:
                    attendance_scope |= Q(
                        class_section__homeroom_teacher=staff,
                        subject__isnull=True,
                    )
                return queryset.filter(attendance_scope).distinct()
            if self.model == school_models.SchoolAssessment:
                if not is_subject_teacher:
                    return queryset.none()
                return queryset.filter(**self.teacher_scope_filter(assignments)).distinct()
            if self.model == school_models.SchoolMark:
                marks_scope = Q()
                if is_subject_teacher:
                    marks_scope |= Q(**self.teacher_scope_filter(assignments))
                if is_class_teacher:
                    marks_scope |= Q(assessment__class_section__homeroom_teacher=staff)
                return queryset.filter(marks_scope).distinct()
            if self.model == school_models.TermResult:
                if not is_class_teacher:
                    return queryset.none()
                return queryset.filter(class_section__homeroom_teacher=staff)
            return queryset.none()
        return queryset

    def guardian_scope_filter(self):
        field = {
            school_models.PupilAttendance: "pupil",
            school_models.SchoolMark: "pupil",
        }.get(self.model)
        if field:
            return Q(**{f"{field}__guardian_links__guardian__person__user": self.request.user}) | Q(
                **{f"{field}__guardian": self.request.user}
            )
        linked_child = Q(
            pupil_placements__pupil__guardian_links__guardian__person__user=self.request.user
        ) | Q(pupil_placements__pupil__guardian=self.request.user)
        if self.model == school_models.TermResult:
            return Q(pupil__guardian_links__guardian__person__user=self.request.user,
                     is_published=True) | Q(pupil__guardian=self.request.user, is_published=True)
        if self.model == school_models.ClassSection:
            return linked_child
        if self.model == school_models.PupilClassPlacement:
            return Q(pupil__guardian_links__guardian__person__user=self.request.user) | Q(
                pupil__guardian=self.request.user
            )
        if self.model == school_models.SchoolTimetable:
            return Q(
                class_section__pupil_placements__status=school_models.PupilClassPlacement.ACTIVE,
                class_section__pupil_placements__pupil__guardian_links__guardian__person__user=self.request.user,
            ) | Q(
                class_section__pupil_placements__status=school_models.PupilClassPlacement.ACTIVE,
                class_section__pupil_placements__pupil__guardian=self.request.user,
            )
        if self.model == school_models.Subject:
            return (
                Q(assignments__class_section__pupil_placements__pupil__guardian_links__guardian__person__user=self.request.user)
                | Q(assignments__class_section__pupil_placements__pupil__guardian=self.request.user)
                | Q(
                    timetable__class_section__pupil_placements__status=school_models.PupilClassPlacement.ACTIVE,
                    timetable__class_section__pupil_placements__pupil__guardian_links__guardian__person__user=self.request.user,
                )
                | Q(
                    timetable__class_section__pupil_placements__status=school_models.PupilClassPlacement.ACTIVE,
                    timetable__class_section__pupil_placements__pupil__guardian=self.request.user,
                )
            )
        if self.model == school_models.ClassAssignment:
            return Q(class_section__pupil_placements__pupil__guardian_links__guardian__person__user=self.request.user) | Q(
                class_section__pupil_placements__pupil__guardian=self.request.user
            )
        if self.model == school_models.GradeLevel:
            return Q(sections__pupil_placements__pupil__guardian_links__guardian__person__user=self.request.user) | Q(
                sections__pupil_placements__pupil__guardian=self.request.user
            )
        return Q(pk__in=[])

    def filter_for_student(self, queryset, student):
        if self.model in (
            school_models.PupilClassPlacement,
            school_models.PupilAttendance,
            school_models.SchoolMark,
            school_models.TermResult,
        ):
            if self.model == school_models.PupilClassPlacement:
                return queryset.filter(pupil=student)
            field = "pupil"
            filters = {field: student}
            if self.model == school_models.TermResult:
                filters["is_published"] = True
            return queryset.filter(**filters)
        if self.model == school_models.ClassSection:
            return queryset.filter(
                Q(pupil_placements__pupil=student)
                | Q(term_results__pupil=student, term_results__is_published=True)
            ).distinct()
        if self.model == school_models.SchoolTimetable:
            return queryset.filter(
                class_section__pupil_placements__pupil=student,
                class_section__pupil_placements__status=school_models.PupilClassPlacement.ACTIVE,
            ).distinct()
        if self.model == school_models.Subject:
            return queryset.filter(
                Q(assignments__class_section__pupil_placements__pupil=student)
                | Q(
                    timetable__class_section__pupil_placements__pupil=student,
                    timetable__class_section__pupil_placements__status=school_models.PupilClassPlacement.ACTIVE,
                )
            ).distinct()
        if self.model == school_models.ClassAssignment:
            return queryset.filter(
                class_section__pupil_placements__pupil=student
            ).distinct()
        if self.model == school_models.GradeLevel:
            return queryset.filter(
                sections__pupil_placements__pupil=student
            ).distinct()
        return queryset.none()

    def filter_for_homeroom(self, queryset, staff):
        section_filter = Q()
        if self.model == school_models.ClassSection:
            return queryset.filter(homeroom_teacher=staff)
        if self.model == school_models.PupilAttendance:
            section_filter = Q(class_section__homeroom_teacher=staff)
        elif self.model == school_models.PupilClassPlacement:
            section_filter = Q(class_section__homeroom_teacher=staff)
        elif self.model in (school_models.SchoolAssessment, school_models.SchoolMark):
            section_filter = Q(assessment__class_section__homeroom_teacher=staff) if self.model == school_models.SchoolMark else Q(class_section__homeroom_teacher=staff)
        elif self.model == school_models.TermResult:
            section_filter = Q(class_section__homeroom_teacher=staff)
        else:
            return queryset.none()
        return queryset.filter(section_filter)

    def teacher_scope_filter(self, assignments):
        if self.model == school_models.SchoolMark:
            return {
                "assessment__class_section__in": assignments.values("class_section"),
                "assessment__subject__in": assignments.values("subject"),
            }
        return {
            "class_section__in": assignments.values("class_section"),
            "subject__in": assignments.values("subject"),
        }

    def validate_teacher_assignment(self, class_section, subject=None):
        user = self.request.user
        if subject is not None and (user.has_role(User.TEACHER) or user.has_role(User.SUBJECT_TEACHER)):
            if not user.has_role(User.SUBJECT_TEACHER):
                raise PermissionDenied("You are not assigned to teach this class and subject.")
            if not Staff.objects.filter(
                person__user=user,
                tenant_id=user.tenant_id,
                school_assignments__class_section=class_section,
                school_assignments__subject=subject,
            ).exists():
                raise PermissionDenied("You are not assigned to teach this class and subject.")
        elif subject is None:
            if user.has_role(User.TEACHER) or user.has_role(User.CLASS_TEACHER) or user.has_role(User.SUBJECT_TEACHER):
                if not user.has_role(User.CLASS_TEACHER):
                    raise PermissionDenied("Only the assigned class teacher can record class attendance.")
                if not school_models.ClassSection.objects.filter(
                    pk=class_section.pk, homeroom_teacher__person__user=user
                ).exists():
                    raise PermissionDenied("You are not the homeroom teacher for this class.")

    def validate_pupil_class_section(self, pupil, class_section):
        if pupil.tenant_id != self.request.user.tenant_id or pupil.mode != Tenant.SCHOOL:
            raise ValidationError({"pupil": "Choose a school pupil from your institution."})
        if not school_models.PupilClassPlacement.objects.filter(
            tenant_id=self.request.user.tenant_id,
            pupil=pupil,
            class_section=class_section,
            status=school_models.PupilClassPlacement.ACTIVE,
        ).exists():
            raise ValidationError({"pupil": "The pupil must be actively placed in this class."})

    def validate_school_teacher(self, staff, field_name):
        if staff is None:
            return
        tenant_id = self.request.user.tenant_id
        is_active_teacher = Staff.objects.filter(
            pk=staff.pk,
            tenant_id=tenant_id,
            is_active=True,
            person__user__tenant_id=tenant_id,
            person__user__role=User.TEACHER,
            person__user__is_active=True,
        ).exists()
        if not is_active_teacher:
            raise ValidationError({field_name: "Choose an active teacher from your institution."})

    def validate_timetable_period(self, attrs, instance=None):
        period_index = attrs.get(
            "period_index", instance.period_index if instance else None
        )
        duplicate_index = school_models.TimetablePeriod.objects.filter(
            tenant_id=self.request.user.tenant_id,
            period_index=period_index,
        )
        if instance:
            duplicate_index = duplicate_index.exclude(pk=instance.pk)
        if duplicate_index.exists():
            raise ValidationError({"period_index": "This period index is already in use."})

        start_time = attrs.get("start_time", instance.start_time if instance else None)
        end_time = attrs.get("end_time", instance.end_time if instance else None)
        if start_time and end_time and end_time <= start_time:
            raise ValidationError({"end_time": "End time must be after start time."})

    def validate_school_timetable(self, attrs, instance=None):
        class_section = attrs.get(
            "class_section", instance.class_section if instance else None
        )
        teacher = attrs.get("teacher", instance.teacher if instance else None)
        day_of_week = attrs.get(
            "day_of_week", instance.day_of_week if instance else None
        )
        school_period = attrs.get(
            "school_period", instance.school_period if instance else None
        )
        if school_period is None or school_period.tenant_id != self.request.user.tenant_id:
            raise ValidationError({"school_period": "Choose a period configured by your school."})

        conflicts = school_models.SchoolTimetable.objects.filter(
            tenant_id=self.request.user.tenant_id,
            day_of_week=day_of_week,
            school_period=school_period,
        )
        if instance:
            conflicts = conflicts.exclude(pk=instance.pk)
        if conflicts.filter(class_section=class_section).exists():
            raise ValidationError(
                {"school_period": "This class already has a lesson in that period on that day."}
            )
        if conflicts.filter(teacher=teacher).exists():
            raise ValidationError(
                {"teacher": "This teacher already has a lesson in that period on that day."}
            )

    @transaction.atomic
    def perform_create(self, serializer):
        self.check_role(self.get_model_roles()[1])
        attrs = serializer.validated_data
        if self.model == school_models.TimetablePeriod:
            self.validate_timetable_period(attrs)
        if self.model == school_models.ClassSection:
            self.validate_school_teacher(attrs.get("homeroom_teacher"), "homeroom_teacher")
        elif self.model in (school_models.ClassAssignment, school_models.SchoolTimetable):
            self.validate_school_teacher(attrs.get("teacher"), "teacher")
        if self.model == school_models.SchoolTimetable:
            self.validate_school_timetable(attrs)
        if self.model == school_models.PupilClassPlacement:
            pupil = Student.objects.select_for_update().get(pk=attrs["pupil"].pk)
            section = school_models.ClassSection.objects.select_for_update().get(
                pk=attrs["class_section"].pk
            )
            academic_year = attrs["academic_year"]
            if pupil.tenant_id != self.request.user.tenant_id or pupil.mode != Tenant.SCHOOL:
                raise ValidationError({"pupil": "Choose a school pupil from your institution."})
            if section.tenant_id != self.request.user.tenant_id:
                raise ValidationError({"class_section": "Choose a class from your institution."})
            if section.academic_year != academic_year:
                raise ValidationError({"academic_year": "Placement year must match the class section year."})
            if (
                attrs.get("status", school_models.PupilClassPlacement.ACTIVE)
                == school_models.PupilClassPlacement.ACTIVE
                and school_models.PupilClassPlacement.objects.filter(
                    class_section=section,
                    status=school_models.PupilClassPlacement.ACTIVE,
                ).count() >= section.capacity
            ):
                raise ValidationError({"class_section": "This class section has reached capacity."})
            serializer.save(tenant=self.request.user.tenant)
            return
        if self.model == school_models.PromotionDecision:
            pupil = attrs["pupil"]
            if pupil.tenant_id != self.request.user.tenant_id:
                raise ValidationError({"pupil": "Pupil must belong to this institution."})
            if attrs["decision"] == school_models.PromotionDecision.PROMOTED:
                published = school_models.TermResult.objects.filter(
                    tenant_id=self.request.user.tenant_id,
                    pupil=pupil,
                    class_section__grade_level=attrs["from_grade"],
                    academic_period__academic_year=attrs["academic_year"],
                    is_published=True,
                )
                all_results = school_models.TermResult.objects.filter(
                    tenant_id=self.request.user.tenant_id,
                    pupil=pupil,
                    class_section__grade_level=attrs["from_grade"],
                    academic_period__academic_year=attrs["academic_year"],
                )
                if not all_results.exists() or all_results.count() != published.count():
                    raise ValidationError(
                        "Publish all term results for this academic year before promotion."
                    )
            serializer.save(tenant=self.request.user.tenant, decided_by=self.request.user)
            return
        if self.model == school_models.PupilAttendance:
            section = attrs["class_section"]
            subject = attrs.get("subject")
            self.validate_teacher_assignment(section, subject)
            pupil = attrs["pupil"]
            self.validate_pupil_class_section(pupil, section)
            period = attrs.get("academic_period")
            if period and (
                period.tenant_id != section.tenant_id
                or period.mode != Tenant.SCHOOL
                or period.academic_year != section.academic_year
            ):
                raise ValidationError({"academic_period": "Choose a school term for this class year."})
            record = serializer.save(tenant=self.request.user.tenant, recorded_by=self.request.user)
            if record.status == school_models.PupilAttendance.ABSENT:
                for guardian in GuardianLink.objects.filter(
                    tenant=record.tenant, student=pupil
                ).select_related("guardian__person__user"):
                    linked_user = getattr(guardian.guardian.person, "user", None)
                    if linked_user:
                        Notification.objects.create(
                            tenant=record.tenant,
                            recipient_user=linked_user,
                            title="Pupil marked absent",
                            message=f"{pupil.full_name} was marked absent on {record.date}.",
                        )
            return
        if self.model == school_models.SchoolAssessment:
            class_section = attrs["class_section"]
            subject = attrs["subject"]
            period = attrs["academic_period"]
            self.validate_teacher_assignment(class_section, subject)
            if (
                class_section.tenant_id != self.request.user.tenant_id
                or subject.tenant_id != self.request.user.tenant_id
                or period.tenant_id != self.request.user.tenant_id
                or period.mode != Tenant.SCHOOL
                or period.academic_year != class_section.academic_year
            ):
                raise ValidationError("Assessment class, subject, and term must match your school year.")
            serializer.save(tenant=self.request.user.tenant, created_by=Staff.objects.filter(person__user=self.request.user, tenant_id=self.request.user.tenant_id).first())
            return
        if self.model == school_models.SchoolMark:
            assessment = attrs["assessment"]
            self.validate_teacher_assignment(assessment.class_section, assessment.subject)
            self.validate_pupil_class_section(attrs["pupil"], assessment.class_section)
            if attrs["score"] > assessment.max_score:
                raise ValidationError({"score": "Score cannot exceed the assessment maximum."})
            serializer.save(tenant=self.request.user.tenant, entered_by=self.request.user)
            return
        serializer.save(tenant=self.request.user.tenant)

    def perform_update(self, serializer):
        self.check_role(self.get_model_roles()[1])
        if self.model == school_models.TimetablePeriod:
            self.validate_timetable_period(serializer.validated_data, serializer.instance)
        if self.model == school_models.ClassSection:
            self.validate_school_teacher(
                serializer.validated_data.get(
                    "homeroom_teacher", serializer.instance.homeroom_teacher
                ),
                "homeroom_teacher",
            )
        elif self.model in (school_models.ClassAssignment, school_models.SchoolTimetable):
            self.validate_school_teacher(
                serializer.validated_data.get("teacher", serializer.instance.teacher),
                "teacher",
            )
        if self.model == school_models.SchoolTimetable:
            self.validate_school_timetable(serializer.validated_data, serializer.instance)
        if self.model == school_models.PupilClassPlacement:
            placement = serializer.instance
            pupil = serializer.validated_data.get("pupil", placement.pupil)
            section = serializer.validated_data.get("class_section", placement.class_section)
            year = serializer.validated_data.get("academic_year", placement.academic_year)
            status = serializer.validated_data.get("status", placement.status)
            if pupil.tenant_id != self.request.user.tenant_id or pupil.mode != Tenant.SCHOOL:
                raise ValidationError({"pupil": "Choose a school pupil from your institution."})
            if section.tenant_id != self.request.user.tenant_id or section.academic_year != year:
                raise ValidationError({"class_section": "Choose a class for the placement year in your institution."})
            if status == school_models.PupilClassPlacement.ACTIVE:
                occupied = school_models.PupilClassPlacement.objects.filter(
                    class_section=section,
                    status=school_models.PupilClassPlacement.ACTIVE,
                ).exclude(pk=placement.pk).count()
                if occupied >= section.capacity:
                    raise ValidationError({"class_section": "This class section has reached capacity."})
            serializer.save()
            return
        if self.model == school_models.TermResult and serializer.instance.is_published:
            raise PermissionDenied("Published term results are locked.")
        if self.model == school_models.TermResult and self.request.user.has_role(User.CLASS_TEACHER):
            if not self.request.user.role_codes & SCHOOL_ADMIN:
                if set(serializer.validated_data) - {"homeroom_remarks"}:
                    raise PermissionDenied("Class teachers may update only homeroom remarks.")
                staff_id = Staff.objects.filter(
                    person__user=self.request.user,
                    tenant_id=self.request.user.tenant_id,
                ).values_list("pk", flat=True).first()
                if serializer.instance.class_section.homeroom_teacher_id != staff_id:
                    raise PermissionDenied("Only the assigned class teacher may add homeroom remarks.")
            serializer.save()
            return
        if self.model == school_models.SchoolAssessment:
            class_section = serializer.validated_data.get(
                "class_section", serializer.instance.class_section
            )
            subject = serializer.validated_data.get("subject", serializer.instance.subject)
            academic_period = serializer.validated_data.get(
                "academic_period", serializer.instance.academic_period
            )
            self.validate_teacher_assignment(class_section, subject)
            if (
                class_section.tenant_id != self.request.user.tenant_id
                or subject.tenant_id != self.request.user.tenant_id
                or academic_period.tenant_id != self.request.user.tenant_id
                or academic_period.mode != Tenant.SCHOOL
                or academic_period.academic_year != class_section.academic_year
            ):
                raise ValidationError("Assessment class, subject, and term must match your school year.")
            serializer.save()
            return
        if self.model == school_models.PupilAttendance:
            class_section = serializer.validated_data.get(
                "class_section", serializer.instance.class_section
            )
            pupil = serializer.validated_data.get("pupil", serializer.instance.pupil)
            subject = serializer.validated_data.get("subject", serializer.instance.subject)
            self.validate_teacher_assignment(class_section, subject)
            self.validate_pupil_class_section(pupil, class_section)
            period = serializer.validated_data.get(
                "academic_period", serializer.instance.academic_period
            )
            if period and (
                period.tenant_id != class_section.tenant_id
                or period.mode != Tenant.SCHOOL
                or period.academic_year != class_section.academic_year
            ):
                raise ValidationError({"academic_period": "Choose a school term for this class year."})
            serializer.save(recorded_by=self.request.user)
            return
        if self.model == school_models.SchoolMark:
            assessment = serializer.validated_data.get(
                "assessment", serializer.instance.assessment
            )
            pupil = serializer.validated_data.get("pupil", serializer.instance.pupil)
            self.validate_teacher_assignment(assessment.class_section, assessment.subject)
            self.validate_pupil_class_section(pupil, assessment.class_section)
            if serializer.validated_data.get("score", serializer.instance.score) > assessment.max_score:
                raise ValidationError({"score": "Score cannot exceed the assessment maximum."})
            serializer.save(entered_by=self.request.user)
            return
        serializer.save()

    def perform_destroy(self, instance):
        if self.request.user.role_codes & {
            User.TEACHER, User.CLASS_TEACHER, User.SUBJECT_TEACHER,
        }:
            raise PermissionDenied("Teachers cannot delete academic records.")
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def calculate(self, request, pk=None):
        if self.model != school_models.TermResult:
            raise ValidationError("Calculate is only supported for term results.")
        self.check_role(SCHOOL_ADMIN)
        result = self.get_object()
        if result.is_published:
            raise PermissionDenied("Published term results are locked.")
        assessments = school_models.SchoolAssessment.objects.filter(
            tenant=result.tenant,
            class_section=result.class_section,
            academic_period=result.academic_period,
        ).prefetch_related("marks")
        subject_totals = {}
        for assessment in assessments:
            mark = assessment.marks.filter(pupil=result.pupil).first()
            if not mark:
                continue
            subject = assessment.subject
            scores = subject_totals.setdefault(
                subject.code, {"name": subject.name, "weighted_score": 0.0, "weight": 0.0}
            )
            percent = float(mark.score / assessment.max_score * 100)
            scores["weighted_score"] += percent * float(assessment.weight_percent)
            scores["weight"] += float(assessment.weight_percent)
        if not subject_totals:
            raise ValidationError("No assessment marks are available for this pupil and term.")
        subject_scores = {
            code: {
                "name": item["name"],
                "score": round(item["weighted_score"] / item["weight"], 2),
            }
            for code, item in subject_totals.items()
            if item["weight"] > 0
        }
        average = round(
            sum(item["score"] for item in subject_scores.values()) / len(subject_scores), 2
        )
        result.subject_scores_json = subject_scores
        result.total_average = average
        result.grade_letter = self.grade_letter(result.tenant.grading_scale_json, average)
        attendance = school_models.PupilAttendance.objects.filter(
            tenant=result.tenant,
            pupil=result.pupil,
            class_section=result.class_section,
            academic_period=result.academic_period,
        )
        result.attendance_summary_json = {
            status: attendance.filter(status=status).count()
            for status, _ in school_models.PupilAttendance.STATUSES
        }
        result.save(
            update_fields=[
                "subject_scores_json",
                "total_average",
                "grade_letter",
                "attendance_summary_json",
            ]
        )
        classmates = list(
            school_models.TermResult.objects.filter(
                tenant=result.tenant,
                class_section=result.class_section,
                academic_period=result.academic_period,
                total_average__isnull=False,
            ).order_by("-total_average", "pupil_id")
        )
        previous_average = None
        current_rank = 0
        for position, term_result in enumerate(classmates, start=1):
            if term_result.total_average != previous_average:
                current_rank = position
            previous_average = term_result.total_average
            if term_result.class_rank != current_rank:
                term_result.class_rank = current_rank
                term_result.save(update_fields=["class_rank"])
        return Response(self.get_serializer(result).data)

    @staticmethod
    def grade_letter(grading_scale, average):
        if isinstance(grading_scale, list):
            ranges = grading_scale
        elif isinstance(grading_scale, Mapping):
            ranges = [
                {"letter": letter, **definition}
                for letter, definition in grading_scale.items()
                if isinstance(definition, Mapping)
            ]
        else:
            ranges = []
        for item in sorted(ranges, key=lambda row: row.get("min", 0), reverse=True):
            if average >= float(item.get("min", 0)):
                return str(item.get("letter", ""))
        for threshold, letter in ((80, "A"), (70, "B"), (60, "C"), (50, "D")):
            if average >= threshold:
                return letter
        return "F"

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        if self.model != school_models.TermResult:
            raise ValidationError("Publish is only supported for term results.")
        self.check_role(SCHOOL_ADMIN)
        result = self.get_object()
        if not result.subject_scores_json:
            raise ValidationError("Calculate and finalize term marks before publication.")
        result.is_published = True
        result.published_at = timezone.now()
        result.save(update_fields=["is_published", "published_at"])
        return Response(self.get_serializer(result).data)


class UniversityModelViewSet(DomainModelViewSet):
    mode = Tenant.UNIVERSITY
    model_roles = {
        university_models.Faculty: (UNIVERSITY_READ, {User.INSTITUTION_ADMIN}),
        university_models.Department: (UNIVERSITY_READ, UNIVERSITY_ADMIN),
        university_models.Program: (
            UNIVERSITY_READ | {User.FINANCE_OFFICER},
            UNIVERSITY_ADMIN,
        ),
        university_models.Curriculum: (UNIVERSITY_READ, UNIVERSITY_ADMIN),
        university_models.Course: (UNIVERSITY_READ, UNIVERSITY_ADMIN),
        university_models.CoursePrerequisite: (UNIVERSITY_READ, UNIVERSITY_ADMIN),
        university_models.Semester: (UNIVERSITY_READ, {User.INSTITUTION_ADMIN, User.DEPT_HEAD, User.ADVISER}),
        university_models.CourseOffering: (UNIVERSITY_READ, {User.INSTITUTION_ADMIN, User.DEPT_HEAD}),
        university_models.CourseRegistration: (UNIVERSITY_READ, {User.INSTITUTION_ADMIN, User.ADVISER, User.UNI_STUDENT}),
        university_models.UniversityAssessment: (UNIVERSITY_READ, {User.INSTITUTION_ADMIN, User.DEPT_HEAD, User.LECTURER}),
        university_models.UniversityGrade: (UNIVERSITY_READ, {User.INSTITUTION_ADMIN, User.DEPT_HEAD, User.LECTURER}),
        university_models.GradeApproval: (UNIVERSITY_READ, {User.INSTITUTION_ADMIN, User.DEPT_HEAD, User.DEAN}),
        university_models.TranscriptEntry: (UNIVERSITY_READ, {User.INSTITUTION_ADMIN, User.DEPT_HEAD, User.DEAN}),
        university_models.GraduationClearance: (UNIVERSITY_READ, {User.INSTITUTION_ADMIN, User.DEAN, User.ADVISER}),
    }

    def get_model_roles(self):
        return self.model_roles[self.model]

    def get_queryset(self):
        self.allowed_read_roles, self.allowed_write_roles = self.get_model_roles()
        return super().get_queryset()

    def check_role(self, roles):
        self.allowed_read_roles, self.allowed_write_roles = self.get_model_roles()
        super().check_role(roles)

    def scope_queryset(self, queryset):
        user = self.request.user
        if user.has_role(User.UNI_STUDENT):
            student = Student.objects.filter(user=user, tenant_id=user.tenant_id).first()
            if student is None:
                return queryset.none()
            if self.model == university_models.CourseRegistration:
                return queryset.filter(student=student)
            if self.model == university_models.TranscriptEntry:
                return queryset.filter(student=student)
            if self.model == university_models.GraduationClearance:
                return queryset.filter(student=student)
            if self.model == university_models.Course:
                return queryset
            return queryset.none()
        if user.has_role(User.LECTURER):
            staff = Staff.objects.filter(person__user=user, tenant_id=user.tenant_id).first()
            if staff is None:
                return queryset.none()
            if self.model in (
                university_models.CourseOffering,
                university_models.UniversityAssessment,
                university_models.UniversityGrade,
                university_models.GradeApproval,
            ):
                return queryset.filter(**self.lecturer_scope(staff))
            return queryset.none()
        if user.has_role(User.ADVISER) and self.model == university_models.CourseRegistration:
            return queryset.filter(status=university_models.CourseRegistration.PENDING_ADVISER)
        return queryset

    def lecturer_scope(self, staff):
        return {
            university_models.CourseOffering: {"lecturer": staff},
            university_models.UniversityAssessment: {"course_offering__lecturer": staff},
            university_models.UniversityGrade: {"registration__course_offering__lecturer": staff},
            university_models.GradeApproval: {"course_offering__lecturer": staff},
        }[self.model]

    @transaction.atomic
    def perform_create(self, serializer):
        self.check_role(self.get_model_roles()[1])
        attrs = serializer.validated_data
        if self.model == university_models.CourseRegistration:
            self.register_course(serializer, attrs)
            return
        if self.model == university_models.UniversityGrade:
            registration = attrs["registration"]
            if registration.tenant_id != self.request.user.tenant_id:
                raise ValidationError({"registration": "Registration must belong to your institution."})
            staff_id = Staff.objects.filter(
                person__user=self.request.user, tenant_id=self.request.user.tenant_id
            ).values_list("id", flat=True).first()
            if self.request.user.has_role(User.LECTURER) and registration.course_offering.lecturer_id != staff_id:
                raise PermissionDenied("You can enter grades only for your assigned offerings.")
            serializer.save(
                tenant=self.request.user.tenant,
                status=university_models.UniversityGrade.DRAFT,
            )
            return
        if self.model == university_models.CourseOffering:
            if attrs["course"].tenant_id != self.request.user.tenant_id or attrs["semester"].tenant_id != self.request.user.tenant_id:
                raise ValidationError("Course and semester must belong to your institution.")
        serializer.save(tenant=self.request.user.tenant)

    def perform_update(self, serializer):
        self.check_role(self.get_model_roles()[1])
        if self.model != university_models.UniversityGrade:
            super().perform_update(serializer)
            return
        grade = serializer.instance
        if grade.status == university_models.UniversityGrade.APPROVED:
            raise PermissionDenied("Approved university grades are immutable.")
        if "status" in serializer.validated_data:
            raise ValidationError({"status": "Use the submit action to change grade status."})
        registration = serializer.validated_data.get("registration", grade.registration)
        if registration.tenant_id != self.request.user.tenant_id:
            raise ValidationError({"registration": "Registration must belong to your institution."})
        staff_id = Staff.objects.filter(
            person__user=self.request.user, tenant_id=self.request.user.tenant_id
        ).values_list("id", flat=True).first()
        if (
            self.request.user.has_role(User.LECTURER)
            and registration.course_offering.lecturer_id != staff_id
        ):
            raise PermissionDenied("You can edit grades only for your assigned offerings.")
        serializer.save()

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        if self.model != university_models.UniversityGrade:
            raise ValidationError("Submit is only supported for university grades.")
        self.check_role(self.get_model_roles()[1])
        grade = self.get_object()
        if grade.status != university_models.UniversityGrade.DRAFT:
            raise ValidationError("Only draft grades can be submitted.")
        assessments = list(
            university_models.UniversityAssessment.objects.filter(
                tenant=grade.tenant,
                course_offering=grade.registration.course_offering,
            ).order_by("pk")
        )
        if not assessments:
            raise ValidationError("Add course assessments before submitting grades.")
        if sum((assessment.weight_percent for assessment in assessments), Decimal("0")) != Decimal("100"):
            raise ValidationError("Course assessment weights must total 100 percent.")
        scores = grade.assessment_scores_json
        if not isinstance(scores, Mapping):
            raise ValidationError({"assessment_scores_json": "Provide scores keyed by assessment ID."})
        expected_keys = {str(assessment.pk) for assessment in assessments}
        if set(scores) != expected_keys:
            raise ValidationError({
                "assessment_scores_json": "Provide exactly one score for every assessment, keyed by assessment ID."
            })
        total = Decimal("0")
        for assessment in assessments:
            try:
                score = Decimal(str(scores[str(assessment.pk)]))
            except (InvalidOperation, TypeError, ValueError):
                raise ValidationError({"assessment_scores_json": f"Invalid score for assessment {assessment.pk}."})
            if not score.is_finite() or score < 0 or score > assessment.max_score:
                raise ValidationError({
                    "assessment_scores_json": f"Score for assessment {assessment.pk} must be between 0 and {assessment.max_score}."
                })
            total += score / assessment.max_score * assessment.weight_percent
        total = total.quantize(Decimal("0.01"))
        bands = grade.tenant.grading_scale_json
        letter, points = self.university_grade_band(bands, total)
        grade.total_score = total
        grade.letter_grade = letter
        grade.grade_point = points
        grade.status = university_models.UniversityGrade.SUBMITTED
        grade.save(update_fields=["total_score", "letter_grade", "grade_point", "status"])
        AuditEvent.objects.create(
            tenant=grade.tenant,
            actor=request.user,
            action="university.grade.submitted",
            entity="university_grade",
            entity_id=grade.pk,
        )
        return Response(self.get_serializer(grade).data)

    @staticmethod
    def university_grade_band(grading_scale, score):
        if isinstance(grading_scale, list):
            bands = grading_scale
        elif isinstance(grading_scale, Mapping):
            bands = [
                {"letter": letter, **definition}
                for letter, definition in grading_scale.items()
                if isinstance(definition, Mapping)
            ]
        else:
            bands = []
        for band in sorted(bands, key=lambda row: row.get("min", 0), reverse=True):
            if score >= Decimal(str(band.get("min", 0))):
                points = band.get("grade_point", band.get("points", 0))
                return str(band.get("letter", "")), Decimal(str(points))
        for threshold, letter, points in (
            (Decimal("80"), "A", Decimal("4.0")),
            (Decimal("70"), "B", Decimal("3.0")),
            (Decimal("60"), "C", Decimal("2.0")),
            (Decimal("50"), "D", Decimal("1.0")),
        ):
            if score >= threshold:
                return letter, points
        return "F", Decimal("0.0")

    def register_course(self, serializer, attrs):
        student = attrs["student"]
        offering = attrs["course_offering"]
        semester = attrs["semester"]
        tenant = self.request.user.tenant
        if any(obj.tenant_id != tenant.id for obj in (student, offering, semester)):
            raise ValidationError("Registration records must belong to your institution.")
        if self.request.user.has_role(User.UNI_STUDENT) and student.user_id != self.request.user.id:
            raise PermissionDenied("Students may register courses only for themselves.")
        now = timezone.now()
        if not semester.registration_open <= now <= semester.add_drop_deadline:
            raise ValidationError("Course registration is closed for this semester.")
        current = university_models.CourseRegistration.objects.select_for_update().filter(
            student=student, semester=semester, status__in=[
                university_models.CourseRegistration.REGISTERED,
                university_models.CourseRegistration.PENDING_ADVISER,
            ]
        )
        if current.filter(course_offering__course=offering.course).exists():
            raise ValidationError("This course is already registered for the semester.")
        credits = sum(reg.course_offering.course.credit_hours for reg in current)
        if credits + offering.course.credit_hours > semester.max_credits:
            raise ValidationError("The semester credit limit would be exceeded.")
        enrolled = university_models.CourseRegistration.objects.filter(
            course_offering=offering,
            status__in=[
                university_models.CourseRegistration.REGISTERED,
                university_models.CourseRegistration.PENDING_ADVISER,
            ],
        ).count()
        if enrolled >= offering.capacity:
            raise ValidationError("This course offering has reached capacity.")
        for prerequisite in offering.course.course_prerequisites.select_related("prerequisite_course"):
            passed = university_models.TranscriptEntry.objects.filter(
                tenant=tenant,
                student=student,
                course=prerequisite.prerequisite_course,
                grade_point__gte=prerequisite.min_grade_point,
            ).exists()
            if not passed:
                raise ValidationError(
                    f"Prerequisite not completed: {prerequisite.prerequisite_course.code}."
                )
        if offering.day_of_week is not None and offering.start_time and offering.end_time:
            conflicts = current.filter(
                course_offering__day_of_week=offering.day_of_week,
                course_offering__start_time__lt=offering.end_time,
                course_offering__end_time__gt=offering.start_time,
            )
            if conflicts.exists():
                raise ValidationError("The course conflicts with your registered timetable.")
        serializer.save(
            tenant=tenant,
            status=university_models.CourseRegistration.PENDING_ADVISER,
        )

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        if self.model == university_models.CourseRegistration:
            self.check_role({User.INSTITUTION_ADMIN, User.ADVISER})
            registration = self.get_object()
            if registration.status != university_models.CourseRegistration.PENDING_ADVISER:
                raise ValidationError("Only pending registrations can be approved.")
            registration.status = university_models.CourseRegistration.REGISTERED
            registration.save(update_fields=["status"])
            AuditEvent.objects.create(
                tenant=registration.tenant,
                actor=request.user,
                action="university.registration.approved",
                entity="course_registration",
                entity_id=registration.pk,
            )
            return Response(self.get_serializer(registration).data)
        if self.model == university_models.GradeApproval:
            return self.approve_grade_sheet(request, pk)
        raise ValidationError("Approval is not supported for this resource.")

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def drop(self, request, pk=None):
        if self.model != university_models.CourseRegistration:
            raise ValidationError("Drop is only supported for university registrations.")
        if not (request.user.role_codes & {User.INSTITUTION_ADMIN, User.UNI_STUDENT}):
            raise PermissionDenied("Only the student or institution administrator can drop a registration.")
        registration = self.get_object()
        if request.user.has_role(User.UNI_STUDENT) and registration.student.user_id != request.user.id:
            raise PermissionDenied("Students can drop registrations only for themselves.")
        if registration.status not in (
            university_models.CourseRegistration.PENDING_ADVISER,
            university_models.CourseRegistration.REGISTERED,
        ):
            raise ValidationError("Only pending or registered courses can be dropped.")
        if timezone.now() > registration.semester.add_drop_deadline:
            raise ValidationError("The add/drop deadline has passed.")
        registration.status = university_models.CourseRegistration.DROPPED
        registration.save(update_fields=["status"])
        AuditEvent.objects.create(
            tenant=registration.tenant,
            actor=request.user,
            action="university.registration.dropped",
            entity="course_registration",
            entity_id=registration.pk,
        )
        return Response(self.get_serializer(registration).data)

    @transaction.atomic
    def approve_grade_sheet(self, request, pk):
        self.check_role({User.INSTITUTION_ADMIN, User.DEPT_HEAD, User.DEAN})
        approval = self.get_object()
        grades = university_models.UniversityGrade.objects.select_for_update().filter(
            tenant=approval.tenant,
            registration__course_offering=approval.course_offering,
            status=university_models.UniversityGrade.SUBMITTED,
        ).select_related("registration__student", "registration__semester", "registration__course_offering__course")
        if not grades.exists():
            raise ValidationError("There are no submitted grades to approve.")
        for grade in grades:
            grade.status = university_models.UniversityGrade.APPROVED
            grade.save(update_fields=["status"])
            university_models.TranscriptEntry.objects.update_or_create(
                tenant=grade.tenant,
                student=grade.registration.student,
                semester=grade.registration.semester,
                course=grade.registration.course_offering.course,
                defaults={
                    "credit_hours": grade.registration.course_offering.course.credit_hours,
                    "letter_grade": grade.letter_grade,
                    "grade_point": grade.grade_point or 0,
                    "is_locked": True,
                },
            )
            grade.registration.status = university_models.CourseRegistration.COMPLETED
            grade.registration.save(update_fields=["status"])
        approval.status = university_models.GradeApproval.APPROVED
        approval.approved_by = Staff.objects.filter(
            person__user=request.user, tenant_id=request.user.tenant_id
        ).first()
        approval.approved_at = timezone.now()
        approval.save(update_fields=["status", "approved_by", "approved_at"])
        AuditEvent.objects.create(
            tenant=approval.tenant,
            actor=request.user,
            action="university.grades.approved",
            entity="grade_approval",
            entity_id=approval.pk,
        )
        return Response(self.get_serializer(approval).data)
