import os
import secrets

from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.db.models import Q
from django.utils import timezone
from decimal import Decimal
from django.shortcuts import get_object_or_404
from django.http import FileResponse
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from schools.models import PupilClassPlacement

from .models import (
    AcademicPeriod,
    Application,
    Attendance,
    AuditEvent,
    Course,
    Document,
    Enrollment,
    FeePlan,
    Grade,
    Guardian,
    GuardianLink,
    Invoice,
    Notification,
    Payment,
    Person,
    Plan,
    Registration,
    Student,
    Tenant,
    TenantDomain,
    User,
)
from .serializers import (
    AcademicPeriodSerializer,
    ApplicationSerializer,
    AttendanceSerializer,
    CourseSerializer,
    FeePlanSerializer,
    GradeSerializer,
    InstitutionAccountReadSerializer,
    InstitutionAccountSerializer,
    InstitutionAccountUpdateSerializer,
    InvoiceSerializer,
    PaymentSerializer,
    PlanSerializer,
    RegistrationSerializer,
    StudentDirectorySerializer,
    StudentSerializer,
    TenantSerializer,
    TenantDomainSerializer,
    TenantProvisionSerializer,
)
from .domain import dependent_records


class InstitutionAccountViewSet(viewsets.ViewSet):
    def account_queryset(self, user):
        accounts = User.objects.filter(tenant=user.tenant)
        if user.tenant.mode != Tenant.SCHOOL:
            accounts = accounts.exclude(
                role__in=[User.GUARDIAN, User.PUPIL]
            )
        return accounts.order_by("pk")

    def check_manager_role(self, user):
        if user.has_role(User.PLATFORM_ADMIN) or not user.tenant_id:
            raise PermissionDenied("Institution accounts are managed by institution staff.")
        if user.tenant.mode == Tenant.SCHOOL:
            allowed = user.role_codes & {User.INSTITUTION_ADMIN, User.PRINCIPAL}
        else:
            allowed = user.role_codes & {User.INSTITUTION_ADMIN}
        if not allowed:
            raise PermissionDenied("Your role cannot manage institution accounts.")

    def list(self, request):
        self.check_manager_role(request.user)
        accounts = self.account_queryset(request.user)
        return Response(InstitutionAccountReadSerializer(accounts, many=True).data)

    def get_managed_account(self, request, pk):
        self.check_manager_role(request.user)
        account = get_object_or_404(self.account_queryset(request.user), pk=pk)
        if account == request.user or account.role in (User.PLATFORM_ADMIN, User.INSTITUTION_ADMIN):
            raise PermissionDenied("This account cannot be changed here.")
        if (
            request.user.has_role(User.PRINCIPAL)
            and not request.user.has_role(User.INSTITUTION_ADMIN)
            and account.role == User.PRINCIPAL
        ):
            raise PermissionDenied("A principal cannot manage another principal.")
        return account

    def partial_update(self, request, pk=None):
        account = self.get_managed_account(request, pk)
        serializer = InstitutionAccountUpdateSerializer(
            account, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        account = serializer.save()
        AuditEvent.objects.create(
            tenant=request.user.tenant,
            actor=request.user,
            action="institution.account.updated",
            entity="user",
            entity_id=account.pk,
        )
        return Response(InstitutionAccountReadSerializer(account).data)

    @transaction.atomic
    def destroy(self, request, pk=None):
        account = self.get_managed_account(request, pk)
        if account.role in (User.GUARDIAN, User.PUPIL, User.UNI_STUDENT):
            raise PermissionDenied(
                "Guardian and student logins cannot be deleted here. Deactivate the account instead."
            )
        tenant = request.user.tenant
        account_id = account.pk
        account.delete()
        AuditEvent.objects.create(
            tenant=tenant,
            actor=request.user,
            action="institution.account.deleted",
            entity="user",
            entity_id=account_id,
        )
        return Response(status=204)

    @transaction.atomic
    def create(self, request):
        self.check_manager_role(request.user)
        serializer = InstitutionAccountSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        account = serializer.save()
        AuditEvent.objects.create(
            tenant=request.user.tenant,
            actor=request.user,
            action="institution.account.created",
            entity="user",
            entity_id=account.pk,
            details={"role": account.role},
        )
        data = InstitutionAccountReadSerializer(account).data
        if hasattr(account, "_temporary_password"):
            data["temporary_password"] = account._temporary_password
        return Response(data, status=201)


class CurrentUserView(APIView):
    def get(self, request):
        return Response(
            {
                "id": request.user.id,
                "username": request.user.username,
                "role": request.user.role,
                "role_codes": sorted(request.user.role_codes),
                "tenant": request.user.tenant_id,
                "institution": request.user.tenant.name if request.user.tenant_id else None,
                "student_record": Student.objects.filter(user=request.user)
                .values_list("id", flat=True)
                .first(),
            }
        )


class TenantScopedViewSet(viewsets.ModelViewSet):
    tenant_model = None
    platform_read_all = False
    write_roles = {User.INSTITUTION_ADMIN}

    def get_queryset(self):
        user = self.request.user
        if user.has_role(User.PLATFORM_ADMIN):
            if not self.platform_read_all:
                raise PermissionDenied("Platform administrators cannot view private institution records.")
            queryset = self.tenant_model.objects.all().order_by("pk")
            return queryset if self.platform_read_all else queryset.none()
        if not user.tenant_id:
            return self.tenant_model.objects.none()
        queryset = self.tenant_model.objects.filter(tenant_id=user.tenant_id)
        if any(field.name == "mode" for field in self.tenant_model._meta.fields):
            queryset = queryset.filter(mode=user.tenant.mode)
        elif self.tenant_model == Attendance:
            queryset = queryset.filter(student__mode=Tenant.SCHOOL)
        elif self.tenant_model in (Grade,):
            queryset = queryset.filter(student__mode=user.tenant.mode)
        elif self.tenant_model in (Invoice,):
            queryset = queryset.filter(student__mode=user.tenant.mode)
        elif self.tenant_model == Payment:
            queryset = queryset.filter(invoice__student__mode=user.tenant.mode)
        elif self.tenant_model == Registration:
            queryset = queryset.filter(student__mode=Tenant.UNIVERSITY)
        return queryset.order_by("pk")

    def check_write_role(self):
        if not (self.request.user.role_codes & self.write_roles):
            raise PermissionDenied("Your role cannot modify this record.")

    def target_tenant(self, serializer):
        user = self.request.user
        if not user.has_role(User.PLATFORM_ADMIN):
            if not user.tenant_id:
                raise ValidationError({"tenant": "An institution is required."})
            return user.tenant
        tenant_id = self.request.data.get("tenant")
        try:
            return Tenant.objects.get(pk=tenant_id)
        except (Tenant.DoesNotExist, TypeError, ValueError):
            raise ValidationError({"tenant": "A valid institution is required."})

    def perform_create(self, serializer):
        self.check_write_role()
        tenant = self.target_tenant(serializer)
        save_kwargs = {"tenant": tenant}
        if any(field.name == "mode" for field in self.tenant_model._meta.fields):
            save_kwargs["mode"] = tenant.mode
        serializer.save(**save_kwargs)

    def perform_update(self, serializer):
        self.check_write_role()
        serializer.save()

    def perform_destroy(self, instance):
        self.check_write_role()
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


class TenantViewSet(viewsets.ModelViewSet):
    queryset = Tenant.objects.all()
    serializer_class = TenantSerializer
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def get_serializer_class(self):
        if self.action == "create":
            return TenantProvisionSerializer
        return TenantSerializer

    def get_queryset(self):
        user = self.request.user
        if user.has_role(User.PLATFORM_ADMIN):
            return Tenant.objects.all().order_by("pk")
        if user.tenant_id:
            return Tenant.objects.filter(pk=user.tenant_id).order_by("pk")
        return Tenant.objects.none()

    def perform_create(self, serializer):
        if not self.request.user.has_role(User.PLATFORM_ADMIN):
            raise PermissionDenied("Only the platform administrator can provision institutions.")
        tenant = serializer.save()
        AuditEvent.objects.create(
            tenant=tenant,
            actor=self.request.user,
            action="tenant.created",
            entity="tenant",
            entity_id=tenant.pk,
        )

    def create(self, request, *args, **kwargs):
        if not request.user.has_role(User.PLATFORM_ADMIN):
            raise PermissionDenied("Only the platform administrator can provision institutions.")
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        tenant = serializer.instance
        data = TenantSerializer(tenant, context=self.get_serializer_context()).data
        data["tenant_administrator"] = serializer.context["initial_administrator_credentials"]
        return Response(data, status=201)

    def perform_update(self, serializer):
        user = self.request.user
        if not (user.role_codes & {User.PLATFORM_ADMIN, User.INSTITUTION_ADMIN}):
            raise PermissionDenied("You cannot update institution settings.")
        if serializer.validated_data.get("mode", serializer.instance.mode) != serializer.instance.mode:
            raise ValidationError({"mode": "Institution mode cannot be changed after setup."})
        if user.has_role(User.INSTITUTION_ADMIN) and serializer.instance.pk != user.tenant_id:
            raise PermissionDenied("Cross-tenant access is not allowed.")
        if user.has_role(User.INSTITUTION_ADMIN) and any(
            field in serializer.validated_data for field in ("plan", "is_active")
        ):
            raise PermissionDenied("Only the platform administrator can change plan or institution status.")
        serializer.save()

    def perform_destroy(self, instance):
        if not self.request.user.has_role(User.PLATFORM_ADMIN):
            raise PermissionDenied("Only the platform administrator can delete an institution.")
        instance.delete()


class PlatformResourceViewSet(viewsets.ModelViewSet):
    def check_platform_role(self):
        if not self.request.user.has_role(User.PLATFORM_ADMIN):
            raise PermissionDenied("Only the platform administrator can manage this resource.")

    def get_queryset(self):
        self.check_platform_role()
        return super().get_queryset()

    def perform_create(self, serializer):
        self.check_platform_role()
        resource = serializer.save()
        AuditEvent.objects.create(
            actor=self.request.user,
            action=f"{self.audit_entity}.created",
            entity=self.audit_entity,
            entity_id=resource.pk,
        )

    def perform_update(self, serializer):
        self.check_platform_role()
        resource = serializer.save()
        AuditEvent.objects.create(
            actor=self.request.user,
            action=f"{self.audit_entity}.updated",
            entity=self.audit_entity,
            entity_id=resource.pk,
        )


class PlanViewSet(PlatformResourceViewSet):
    queryset = Plan.objects.all().order_by("name")
    serializer_class = PlanSerializer
    audit_entity = "plan"


class TenantDomainViewSet(PlatformResourceViewSet):
    queryset = TenantDomain.objects.select_related("tenant").all().order_by("domain")
    serializer_class = TenantDomainSerializer
    audit_entity = "tenant_domain"


class ApplicationViewSet(TenantScopedViewSet):
    tenant_model = Application
    serializer_class = ApplicationSerializer
    search_fields = ["applicant_name", "email", "status"]
    write_roles = {User.INSTITUTION_ADMIN, User.PRINCIPAL, User.GUARDIAN}
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        if self.request.user.has_role(User.PLATFORM_ADMIN):
            raise PermissionDenied("Platform administrators cannot view private admissions.")
        queryset = super().get_queryset()
        if self.request.user.tenant and self.request.user.tenant.mode == Tenant.UNIVERSITY:
            if self.request.user.has_role(User.INSTITUTION_ADMIN):
                return queryset
            raise PermissionDenied("Only institution administrators can view university admissions.")
        if self.request.user.role_codes & {User.INSTITUTION_ADMIN, User.PRINCIPAL}:
            return queryset
        if self.request.user.has_role(User.GUARDIAN):
            return queryset.filter(submitted_by=self.request.user)
        raise PermissionDenied("Your role cannot view admissions.")

    def perform_create(self, serializer):
        self.check_write_role()
        tenant = self.target_tenant(serializer)
        user = self.request.user
        if tenant.mode == Tenant.UNIVERSITY and not user.has_role(User.INSTITUTION_ADMIN):
            raise PermissionDenied("Only institution administrators can register university admissions.")
        if user.has_role(User.GUARDIAN) and not (
            user.role_codes & {User.INSTITUTION_ADMIN, User.PRINCIPAL}
        ):
            person = user.person if user.person_id else None
            serializer.save(
                tenant=tenant,
                mode=tenant.mode,
                submitted_by=user,
                guardian_name=person.full_name if person else user.get_full_name(),
                guardian_email=user.email,
                guardian_phone=person.phone if person else "",
            )
            return
        serializer.save(tenant=tenant, mode=tenant.mode, submitted_by=None)

    def perform_update(self, serializer):
        if serializer.instance.mode == Tenant.UNIVERSITY:
            if not self.request.user.has_role(User.INSTITUTION_ADMIN):
                raise PermissionDenied("Only institution administrators can edit university admissions.")
            if serializer.instance.status != Application.PENDING:
                raise ValidationError("Only pending university applications can be edited.")
        if not (self.request.user.role_codes & {User.INSTITUTION_ADMIN, User.PRINCIPAL}):
            raise PermissionDenied("Applicants cannot edit applications after submission.")
        if "status" in serializer.validated_data:
            raise ValidationError("Use the decision action to approve or reject an application.")
        if serializer.validated_data.get("mode", serializer.instance.mode) != serializer.instance.tenant.mode:
            raise ValidationError({"mode": "Mode must match the institution's configured mode."})
        serializer.save()

    def perform_destroy(self, instance):
        if not (self.request.user.role_codes & {User.INSTITUTION_ADMIN, User.PRINCIPAL}):
            raise PermissionDenied("Only institution administrators and principals can delete applications.")
        if instance.status != Application.PENDING:
            raise ValidationError("Only pending applications can be deleted.")
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        if not (request.user.role_codes & {User.INSTITUTION_ADMIN, User.PRINCIPAL}):
            raise PermissionDenied("Only institution administrators and principals can decide applications.")
        decision = request.data.get("status")
        if decision not in (Application.APPROVED, Application.REJECTED):
            raise ValidationError({"status": "Choose approved or rejected."})
        credentials = None
        with transaction.atomic():
            application = get_object_or_404(self.filter_queryset(self.get_queryset()).select_for_update(), pk=pk)
            if application.status != Application.PENDING:
                raise ValidationError("Only pending applications can receive a decision.")
            if application.mode == Tenant.UNIVERSITY and decision == Application.APPROVED:
                validator = self.get_serializer(application, data={}, partial=True)
                validator.is_valid(raise_exception=True)
            application.status = decision
            application.save(update_fields=["status"])
            if application.submitted_by_id:
                Notification.objects.create(
                    tenant=application.tenant,
                    recipient_user=application.submitted_by,
                    title="Admission application updated",
                    message=f"Your application was {decision}.",
                )
            AuditEvent.objects.create(
                tenant=application.tenant,
                actor=request.user,
                action=f"admission.{decision}",
                entity="application",
                entity_id=application.pk,
            )
            if decision == Application.APPROVED:
                person_fields = {
                    "tenant": application.tenant,
                    "full_name": application.applicant_name,
                    "first_name": application.first_name,
                    "middle_name": application.middle_name,
                    "last_name": application.last_name,
                    "date_of_birth": application.date_of_birth,
                    "gender": application.gender,
                    "phone": application.applicant_phone,
                    "email": application.email,
                }
                if application.profile_picture:
                    person_fields["profile_picture"] = application.profile_picture
                person = Person.objects.create(**person_fields)
                student, created = Student.objects.get_or_create(
                    tenant=application.tenant,
                    student_id=f"STU-{application.pk:05d}",
                    defaults={
                        "person": person,
                        "full_name": application.applicant_name,
                        "email": application.email,
                        "mode": application.mode,
                        "level": (
                            application.requested_level
                            if application.mode == Tenant.UNIVERSITY
                            else ""
                        ),
                        "admission_date": timezone.now().date(),
                        "enrollment_history": [
                            {"event": "admitted", "date": timezone.now().date().isoformat()}
                        ],
                    },
                )
                if not created:
                    person.delete()
                    if application.mode == Tenant.UNIVERSITY:
                        raise ValidationError("A student with this admission ID already exists.")
                if application.mode == Tenant.UNIVERSITY:
                    username = f"uni-{application.pk}-{secrets.token_hex(4)}"
                    password = secrets.token_urlsafe(18)
                    account = User.objects.create_user(
                        username=username,
                        password=password,
                        first_name=application.first_name,
                        last_name=application.last_name,
                        email=application.email,
                        tenant=application.tenant,
                        role=User.UNI_STUDENT,
                        person=person,
                    )
                    student.user = account
                    student.save(update_fields=["user"])
                    credentials = {"username": username, "temporary_password": password}
                if (
                    created
                    and application.admission_type == Application.TRANSFER
                    and application.transfer_letter
                ):
                    Document.objects.create(
                        tenant=application.tenant,
                        owner_student=student,
                        doc_type="transfer_letter",
                        title="Transfer letter",
                        file=application.transfer_letter,
                        uploaded_by=request.user,
                    )
                period = AcademicPeriod.objects.filter(
                    tenant=application.tenant, mode=application.mode, is_current=True
                ).first()
                if period is None:
                    year = timezone.now().year
                    period = AcademicPeriod.objects.create(
                        tenant=application.tenant,
                        mode=application.mode,
                        name=f"Admission {year}",
                        academic_year=str(year),
                        starts_on=timezone.now().date().replace(month=1, day=1),
                        ends_on=timezone.now().date().replace(month=12, day=31),
                    )
                Enrollment.objects.get_or_create(
                    tenant=application.tenant,
                    student=student,
                    academic_period=period,
                    defaults={"status": "enrolled"},
                )
                for relationship, parent_name, parent_phone in (
                    ("father", application.father_name, application.father_phone),
                    ("mother", application.mother_name, application.mother_phone),
                ):
                    if not parent_name:
                        continue
                    parent_person = Person.objects.create(
                        tenant=application.tenant,
                        full_name=parent_name,
                        phone=parent_phone,
                    )
                    parent = Guardian.objects.create(
                        person=parent_person,
                        tenant=application.tenant,
                    )
                    GuardianLink.objects.get_or_create(
                        guardian=parent,
                        student=student,
                        defaults={
                            "tenant": application.tenant,
                            "relationship": relationship,
                            "is_primary": relationship == "father",
                        },
                    )
                if application.guardian_name and application.guardian_email:
                    guardian_person, _ = Person.objects.get_or_create(
                        tenant=application.tenant,
                        email=application.guardian_email,
                        defaults={
                            "full_name": application.guardian_name,
                            "phone": application.guardian_phone,
                        },
                    )
                    guardian, _ = Guardian.objects.get_or_create(
                        person=guardian_person, defaults={"tenant": application.tenant}
                    )
                    GuardianLink.objects.get_or_create(
                        guardian=guardian,
                        student=student,
                        defaults={
                            "tenant": application.tenant,
                            "relationship": "guardian",
                            "is_primary": True,
                        },
                    )
                fee_plan = FeePlan.objects.filter(
                    tenant=application.tenant,
                    mode=application.mode,
                    target_level_or_program__in=["", application.requested_level],
                ).order_by("-target_level_or_program").first()
                amount = fee_plan.amount if fee_plan else Decimal("0.00")
                Invoice.objects.get_or_create(
                    tenant=application.tenant,
                    student=student,
                    fee_plan=fee_plan,
                    description=f"Initial admission invoice — {period.name}",
                    defaults={
                        "academic_period": period,
                        "amount": amount,
                        "gross_amount": amount,
                        "net_amount": amount,
                    },
                )
                AuditEvent.objects.create(
                    tenant=application.tenant,
                    actor=request.user,
                    action="admission.enrollment.created",
                    entity="student",
                    entity_id=student.pk,
                    details={"application_id": application.pk},
                )
        data = dict(self.get_serializer(application).data)
        if credentials:
            data.update(credentials)
        response = Response(data)
        response["Cache-Control"] = "no-store"
        return response

    @action(detail=True, methods=["get"])
    def document(self, request, pk=None):
        application = self.get_object()
        if application.mode != Tenant.UNIVERSITY or not request.user.has_role(User.INSTITUTION_ADMIN):
            raise PermissionDenied("Only institution administrators can download university admission documents.")
        name = request.query_params.get("kind")
        if name not in {"admission_photo", "high_school_certificate", "high_school_transcript"}:
            raise ValidationError({"kind": "Choose a valid admission document."})
        document = getattr(application, name)
        if not document:
            from django.http import Http404
            raise Http404("Document not found.")
        response = FileResponse(
            document.open("rb"), as_attachment=True, filename=os.path.basename(document.name),
            content_type="application/octet-stream",
        )
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class StudentViewSet(TenantScopedViewSet):
    tenant_model = Student
    serializer_class = StudentSerializer
    search_fields = ["student_id", "full_name", "email", "level"]
    filterset_fields = ["mode", "status", "level"]
    write_roles = {User.INSTITUTION_ADMIN, User.PRINCIPAL}
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if self.request.user.has_role(User.PLATFORM_ADMIN):
            raise PermissionDenied("Platform administrators cannot view private student records.")
        queryset = super().get_queryset()
        if self.request.user.has_role(User.GUARDIAN):
            return queryset.filter(
                Q(guardian=self.request.user)
                | Q(guardian_links__guardian__person__user=self.request.user)
            ).distinct()
        if self.request.user.role_codes & {User.PUPIL, User.UNI_STUDENT}:
            return queryset.filter(user=self.request.user)
        if self.request.user.role_codes & {
            User.TEACHER,
            User.CLASS_TEACHER,
            User.SUBJECT_TEACHER,
        }:
            staff = self.request.user.person.staff_profile if (
                self.request.user.person_id
                and hasattr(self.request.user.person, "staff_profile")
            ) else None
            if staff is None:
                return queryset.none()
            placements = PupilClassPlacement.objects.filter(
                tenant_id=self.request.user.tenant_id,
                status=PupilClassPlacement.ACTIVE,
            )
            assigned_as_class_teacher = self.request.user.has_role(User.CLASS_TEACHER)
            assigned_to_subjects = self.request.user.has_role(User.SUBJECT_TEACHER)
            if assigned_as_class_teacher and assigned_to_subjects:
                placements = placements.filter(
                    Q(class_section__homeroom_teacher=staff)
                    | Q(class_section__assignments__teacher=staff)
                )
            elif assigned_as_class_teacher:
                placements = placements.filter(class_section__homeroom_teacher=staff)
            elif assigned_to_subjects:
                placements = placements.filter(class_section__assignments__teacher=staff)
            else:
                return queryset.none()
            return queryset.filter(class_placements__in=placements).distinct()
        if self.request.user.has_role(User.LECTURER):
            lecturer = Staff.objects.filter(
                person__user=self.request.user,
                tenant_id=self.request.user.tenant_id,
                is_active=True,
            ).first()
            if lecturer is None:
                return queryset.none()
            return queryset.filter(
                course_registrations__course_offering__lecturer=lecturer
            ).distinct()
        return queryset

    def get_serializer_class(self):
        if self.request.user.role_codes & {
            User.TEACHER, User.CLASS_TEACHER, User.SUBJECT_TEACHER, User.FINANCE_OFFICER,
            User.LECTURER,
        }:
            return StudentDirectorySerializer
        return self.serializer_class

    def perform_create(self, serializer):
        self.check_write_role()
        tenant = self.target_tenant(serializer)
        guardian = serializer.validated_data.get("guardian")
        student_user = serializer.validated_data.get("user")
        for related_user in (guardian, student_user):
            if related_user and related_user.tenant_id != tenant.id:
                raise ValidationError("The linked account must belong to this institution.")
        serializer.save(tenant=tenant, mode=tenant.mode)

    def perform_update(self, serializer):
        self.check_write_role()
        tenant = serializer.instance.tenant
        if serializer.validated_data.get("mode", serializer.instance.mode) != tenant.mode:
            raise ValidationError({"mode": "Mode must match the institution's configured mode."})
        for field in ("guardian", "user"):
            related_user = serializer.validated_data.get(field)
            if related_user and related_user.tenant_id != tenant.id:
                raise ValidationError({field: "The linked account must belong to this institution."})
        serializer.save()

    def perform_destroy(self, instance):
        if instance.user_id:
            raise ValidationError("Remove the pupil's login account before deleting this record.")
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def promote(self, request, pk=None):
        self.check_write_role()
        student = self.get_object()
        if student.mode != Tenant.SCHOOL:
            raise ValidationError("Promotion is only available for school pupils.")
        if student.grades.filter(approved=False).exists() or not student.grades.exists():
            raise ValidationError("Finalize and approve results before promotion.")
        next_level = request.data.get("level", "").strip()
        if not next_level:
            raise ValidationError({"level": "The next grade or class is required."})
        student.enrollment_history.append(
            {
                "event": "promoted",
                "from": student.level,
                "to": next_level,
                "date": timezone.now().date().isoformat(),
            }
        )
        student.level = next_level
        student.save(update_fields=["level", "enrollment_history"])
        AuditEvent.objects.create(
            tenant=student.tenant,
            actor=request.user,
            action="school.student.promoted",
            entity="student",
            entity_id=student.pk,
        )
        return Response(self.get_serializer(student).data)

    @action(detail=True, methods=["get"])
    def transcript(self, request, pk=None):
        student = self.get_object()
        if student.mode != Tenant.UNIVERSITY:
            raise ValidationError("Transcripts are only available for university students.")
        grades = student.grades.filter(approved=True).select_related("course", "period")
        course_results = {}
        for grade in grades:
            key = (grade.course_id, grade.period_id)
            result = course_results.setdefault(
                key,
                {
                    "course": grade.course,
                    "period": grade.period,
                    "weighted_score": Decimal("0"),
                    "weight_total": Decimal("0"),
                },
            )
            result["weighted_score"] += grade.percentage * grade.weight
            result["weight_total"] += grade.weight

        weighted_points = Decimal("0")
        credits = 0
        entries = []
        for result in course_results.values():
            course = result["course"]
            period = result["period"]
            credit_hours = course.credits
            percentage = (
                result["weighted_score"] / result["weight_total"]
            ).quantize(Decimal("0.01"))
            grade_point = min(Decimal("4"), percentage / Decimal("25")).quantize(
                Decimal("0.01")
            )
            weighted_points += grade_point * credit_hours
            credits += credit_hours
            entries.append(
                {
                    "course": course.title,
                    "code": course.code,
                    "period": period.name,
                    "score": str(percentage),
                    "credits": credit_hours,
                    "grade_point": float(grade_point),
                }
            )
        return Response(
            {
                "student": student.full_name,
                "student_id": student.student_id,
                "entries": entries,
                "credits_completed": credits,
                "cgpa": float(
                    (weighted_points / Decimal(credits)).quantize(Decimal("0.01"))
                )
                if credits
                else 0,
            }
        )


class PeriodViewSet(TenantScopedViewSet):
    tenant_model = AcademicPeriod
    serializer_class = AcademicPeriodSerializer
    platform_read_all = True
    filterset_fields = ["mode", "is_current"]

    def perform_create(self, serializer):
        self.check_write_role()
        tenant = self.target_tenant(serializer)
        if serializer.validated_data["starts_on"] > serializer.validated_data["ends_on"]:
            raise ValidationError({"ends_on": "Must be on or after the start date."})
        serializer.save(tenant=tenant, mode=tenant.mode)


class CourseViewSet(TenantScopedViewSet):
    tenant_model = Course
    serializer_class = CourseSerializer
    search_fields = ["code", "title"]
    filterset_fields = ["mode"]
    platform_read_all = True

    def perform_create(self, serializer):
        self.check_write_role()
        tenant = self.target_tenant(serializer)
        self.validate_course_details(serializer, tenant)
        serializer.save(tenant=tenant, mode=tenant.mode)

    def validate_course_details(self, serializer, tenant):
        attrs = serializer.validated_data
        instance = getattr(serializer, "instance", None)
        starts_at = attrs.get("starts_at", instance.starts_at if instance else None)
        ends_at = attrs.get("ends_at", instance.ends_at if instance else None)
        if starts_at and ends_at and starts_at >= ends_at:
            raise ValidationError({"ends_at": "Must be later than the course start time."})
        day_of_week = attrs.get(
            "day_of_week", instance.day_of_week if instance else None
        )
        if day_of_week is not None and day_of_week > 6:
            raise ValidationError({"day_of_week": "Use a weekday value from 0 to 6."})
        prerequisites = attrs.get("prerequisites", [])
        if any(course.tenant_id != tenant.id for course in prerequisites):
            raise ValidationError({"prerequisites": "Prerequisites must belong to this institution."})

    def perform_update(self, serializer):
        self.check_write_role()
        tenant = serializer.instance.tenant
        if serializer.validated_data.get("mode", serializer.instance.mode) != tenant.mode:
            raise ValidationError({"mode": "Mode must match the institution's configured mode."})
        self.validate_course_details(serializer, tenant)
        serializer.save()


class RegistrationViewSet(TenantScopedViewSet):
    tenant_model = Registration
    serializer_class = RegistrationSerializer
    filterset_fields = ["status", "period", "student"]
    write_roles = {User.INSTITUTION_ADMIN, User.LECTURER, User.UNI_STUDENT}
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.has_role(User.GUARDIAN):
            return queryset.filter(
                Q(student__guardian=self.request.user)
                | Q(student__guardian_links__guardian__person__user=self.request.user)
            ).distinct()
        if self.request.user.has_role(User.UNI_STUDENT):
            return queryset.filter(student__user=self.request.user)
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        self.check_write_role()
        tenant = self.target_tenant(serializer)
        student = Student.objects.select_for_update().get(
            pk=serializer.validated_data["student"].pk
        )
        course = Course.objects.select_for_update().get(
            pk=serializer.validated_data["course"].pk
        )
        period = serializer.validated_data["period"]
        if any(obj.tenant_id != tenant.id for obj in (student, course, period)):
            raise ValidationError("Student, course, period and user must belong to the same institution.")
        if (
            self.request.user.has_role(User.UNI_STUDENT)
            and student.user_id != self.request.user.id
        ):
            raise PermissionDenied("Students can register courses only for their own account.")
        if student.mode != Tenant.UNIVERSITY or course.mode != Tenant.UNIVERSITY:
            raise ValidationError("Course registration is only available in university mode.")
        if period.mode != Tenant.UNIVERSITY:
            raise ValidationError("University registration requires a university semester.")
        current = Registration.objects.filter(
            student=student, period=period, status=Registration.REGISTERED
        )
        if current.filter(course=course).exists():
            raise ValidationError("This course is already registered.")
        if current.count() >= 6:
            raise ValidationError("The maximum of 6 courses per semester has been reached.")
        if (
            course.day_of_week is not None
            and course.starts_at is not None
            and course.ends_at is not None
            and current.filter(
                course__day_of_week=course.day_of_week,
                course__starts_at__isnull=False,
                course__ends_at__isnull=False,
                course__starts_at__lt=course.ends_at,
                course__ends_at__gt=course.starts_at,
            ).exists()
        ):
            raise ValidationError("This course conflicts with the student's timetable.")
        if (
            course.registrations.filter(period=period, status=Registration.REGISTERED).count()
            >= course.capacity
        ):
            raise ValidationError("This course section has reached capacity.")
        for prerequisite in course.prerequisites.all():
            passed = any(
                grade.percentage >= 50
                for grade in student.grades.filter(course=prerequisite, approved=True)
            )
            if not passed:
                raise ValidationError(f"Prerequisite not completed: {prerequisite.code}.")
        serializer.save(tenant=tenant)

    @action(detail=True, methods=["post"])
    def drop(self, request, pk=None):
        self.check_write_role()
        registration = self.get_object()
        if registration.status == Registration.DROPPED:
            raise ValidationError("This course registration is already dropped.")
        registration.status = Registration.DROPPED
        registration.save(update_fields=["status"])
        AuditEvent.objects.create(
            tenant=registration.tenant,
            actor=request.user,
            action="university.registration.dropped",
            entity="registration",
            entity_id=registration.pk,
        )
        return Response(self.get_serializer(registration).data)


class AttendanceViewSet(TenantScopedViewSet):
    tenant_model = Attendance
    serializer_class = AttendanceSerializer
    filterset_fields = ["student", "period", "date", "status"]
    write_roles = {User.INSTITUTION_ADMIN}

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.role_codes & {
            User.TEACHER, User.CLASS_TEACHER, User.SUBJECT_TEACHER, User.FINANCE_OFFICER,
        }:
            return queryset.none()
        if self.request.user.has_role(User.GUARDIAN):
            return queryset.filter(
                Q(student__guardian=self.request.user)
                | Q(student__guardian_links__guardian__person__user=self.request.user)
            ).distinct()
        if self.request.user.role_codes & {User.PUPIL, User.UNI_STUDENT}:
            return queryset.filter(student__user=self.request.user)
        return queryset

    def perform_create(self, serializer):
        self.check_write_role()
        student = serializer.validated_data["student"]
        period = serializer.validated_data["period"]
        tenant = self.target_tenant(serializer)
        if student.tenant_id != period.tenant_id or student.tenant_id != tenant.id:
            raise ValidationError("Attendance records must belong to your institution.")
        if student.mode != Tenant.SCHOOL or period.mode != Tenant.SCHOOL:
            raise ValidationError("Attendance is only available for school pupils.")
        serializer.save(tenant=tenant)

    def perform_update(self, serializer):
        self.check_write_role()
        student = serializer.validated_data.get("student", serializer.instance.student)
        period = serializer.validated_data.get("period", serializer.instance.period)
        if (
            student.tenant_id != serializer.instance.tenant_id
            or period.tenant_id != serializer.instance.tenant_id
            or student.mode != Tenant.SCHOOL
            or period.mode != Tenant.SCHOOL
        ):
            raise ValidationError("Attendance records must remain within the same school.")
        serializer.save()


class GradeViewSet(TenantScopedViewSet):
    tenant_model = Grade
    serializer_class = GradeSerializer
    filterset_fields = ["student", "course", "period", "approved"]
    write_roles = {
        User.INSTITUTION_ADMIN,
        User.LECTURER,
    }
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.role_codes & {
            User.TEACHER, User.CLASS_TEACHER, User.SUBJECT_TEACHER, User.FINANCE_OFFICER,
        }:
            return queryset.none()
        if self.request.user.has_role(User.GUARDIAN):
            return queryset.filter(
                Q(student__guardian=self.request.user)
                | Q(student__guardian_links__guardian__person__user=self.request.user),
                approved=True,
            ).distinct()
        if self.request.user.role_codes & {User.PUPIL, User.UNI_STUDENT}:
            return queryset.filter(student__user=self.request.user, approved=True)
        return queryset

    def perform_create(self, serializer):
        self.check_write_role()
        tenant = self.target_tenant(serializer)
        student = serializer.validated_data["student"]
        course = serializer.validated_data["course"]
        period = serializer.validated_data["period"]
        if any(obj.tenant_id != tenant.id for obj in (student, course, period)):
            raise ValidationError("Grade records must belong to the same institution.")
        if student.mode != course.mode or student.mode != period.mode:
            raise ValidationError("Student, course and period must use the same institution mode.")
        if serializer.validated_data["score"] > serializer.validated_data["max_score"]:
            raise ValidationError({"score": "Score cannot exceed the maximum score."})
        serializer.save(tenant=tenant)

    def perform_update(self, serializer):
        self.check_write_role()
        if serializer.instance.approved:
            raise ValidationError("Approved grades are immutable.")
        grade = serializer.instance
        student = serializer.validated_data.get("student", grade.student)
        course = serializer.validated_data.get("course", grade.course)
        period = serializer.validated_data.get("period", grade.period)
        if any(obj.tenant_id != grade.tenant_id for obj in (student, course, period)):
            raise ValidationError("Grade records must remain within the same institution.")
        if student.mode != course.mode or student.mode != period.mode:
            raise ValidationError("Student, course and period must use the same institution mode.")
        score = serializer.validated_data.get("score", grade.score)
        max_score = serializer.validated_data.get("max_score", grade.max_score)
        if score > max_score:
            raise ValidationError({"score": "Score cannot exceed the maximum score."})
        serializer.save()

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        if not request.user.has_role(User.INSTITUTION_ADMIN):
            raise PermissionDenied("Only an administrator can approve grades.")
        grade = self.get_object()
        grade.approved = True
        grade.save(update_fields=["approved"])
        AuditEvent.objects.create(
            tenant=grade.tenant,
            actor=request.user,
            action="grade.approved",
            entity="grade",
            entity_id=grade.pk,
        )
        return Response(self.get_serializer(grade).data)


class FeePlanViewSet(TenantScopedViewSet):
    tenant_model = FeePlan
    serializer_class = FeePlanSerializer
    write_roles = {User.INSTITUTION_ADMIN, User.FINANCE}

    def perform_create(self, serializer):
        tenant = self.target_tenant(serializer)
        self.check_write_role()
        serializer.save(tenant=tenant, mode=tenant.mode)

    def perform_update(self, serializer):
        self.check_write_role()
        tenant = serializer.instance.tenant
        if serializer.validated_data.get("mode", serializer.instance.mode) != tenant.mode:
            raise ValidationError({"mode": "Mode must match the institution's configured mode."})
        serializer.save()


class InvoiceViewSet(TenantScopedViewSet):
    tenant_model = Invoice
    serializer_class = InvoiceSerializer
    filterset_fields = ["student"]
    write_roles = {User.INSTITUTION_ADMIN, User.FINANCE}
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.has_role(User.GUARDIAN):
            return queryset.filter(
                Q(student__guardian=self.request.user)
                | Q(student__guardian_links__guardian__person__user=self.request.user)
            ).distinct()
        if self.request.user.role_codes & {User.PUPIL, User.UNI_STUDENT}:
            return queryset.filter(student__user=self.request.user)
        return queryset

    def perform_create(self, serializer):
        self.check_write_role()
        tenant = self.target_tenant(serializer)
        student = serializer.validated_data["student"]
        fee_plan = serializer.validated_data.get("fee_plan")
        if student.tenant_id != tenant.id:
            raise ValidationError("Student must belong to your institution.")
        if serializer.validated_data["amount"] <= 0:
            raise ValidationError({"amount": "Invoice amount must be positive."})
        if fee_plan and fee_plan.tenant_id != student.tenant_id:
            raise ValidationError("Fee plan must belong to the student's institution.")
        serializer.save(tenant=tenant)

    def perform_update(self, serializer):
        self.check_write_role()
        invoice = serializer.instance
        student = serializer.validated_data.get("student", invoice.student)
        fee_plan = serializer.validated_data.get("fee_plan", invoice.fee_plan)
        if student.tenant_id != invoice.tenant_id:
            raise ValidationError("Invoice student cannot be moved to another institution.")
        if fee_plan and fee_plan.tenant_id != invoice.tenant_id:
            raise ValidationError("Fee plan must belong to the invoice's institution.")
        if "amount" in serializer.validated_data and invoice.payments.exists():
            raise ValidationError("Invoice amount cannot change after payments are recorded.")
        serializer.save()


class PaymentViewSet(TenantScopedViewSet):
    tenant_model = Payment
    serializer_class = PaymentSerializer
    write_roles = {User.INSTITUTION_ADMIN, User.FINANCE}
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.has_role(User.GUARDIAN):
            return queryset.filter(
                Q(invoice__student__guardian=self.request.user)
                | Q(invoice__student__guardian_links__guardian__person__user=self.request.user)
            ).distinct()
        if self.request.user.role_codes & {User.PUPIL, User.UNI_STUDENT}:
            return queryset.filter(invoice__student__user=self.request.user)
        return queryset

    def perform_create(self, serializer):
        self.check_write_role()
        with transaction.atomic():
            invoice = Invoice.objects.select_for_update().get(
                pk=serializer.validated_data["invoice"].pk
            )
            amount = serializer.validated_data["amount"]
            if (
                not self.request.user.has_role(User.PLATFORM_ADMIN)
                and invoice.tenant_id != self.request.user.tenant_id
            ):
                raise ValidationError("Invoice must belong to your institution.")
            if amount <= 0 or amount > invoice.balance:
                raise ValidationError(
                    {"amount": "Payment must be positive and no greater than the outstanding balance."}
                )
            payment = serializer.save(tenant=invoice.tenant)
            payment.received_by = self.request.user
            payment.save(update_fields=["received_by"])
            invoice.status = Invoice.PAID if invoice.balance == 0 else Invoice.PARTIAL
            invoice.save(update_fields=["status"])
            AuditEvent.objects.create(
                tenant=invoice.tenant,
                actor=self.request.user,
                action="fee.payment.posted",
                entity="payment",
                entity_id=payment.pk,
                details={"invoice_id": invoice.pk, "amount": str(payment.amount)},
            )
