from django.db.models import Q
from rest_framework.exceptions import PermissionDenied

from .domain import DomainModelViewSet, serializer_for
from .models import (
    AcademicPeriod,
    AuditEvent,
    Document,
    Enrollment,
    FeePlan,
    Guardian,
    GuardianLink,
    Notification,
    Person,
    Permission,
    Role,
    Staff,
    Student,
    Tenant,
    User,
)


SHARED_MODELS = {
    "people": Person,
    "staff": Staff,
    "guardians": Guardian,
    "guardian-links": GuardianLink,
    "enrollments": Enrollment,
    "notifications": Notification,
    "documents": Document,
    "roles": Role,
    "permissions": Permission,
    "audit-events": AuditEvent,
    "academic-periods": AcademicPeriod,
    "fee-plans": FeePlan,
}

READ_ROLES = {
    User.INSTITUTION_ADMIN,
    User.PRINCIPAL,
    User.TEACHER,
    User.CLASS_TEACHER,
    User.SUBJECT_TEACHER,
    User.GUARDIAN,
    User.PUPIL,
    User.DEAN,
    User.DEPT_HEAD,
    User.LECTURER,
    User.ADVISER,
    User.UNI_STUDENT,
}
ADMIN_ROLES = {User.INSTITUTION_ADMIN}


class SharedModelViewSet(DomainModelViewSet):
    model_roles = {
        Person: (READ_ROLES, ADMIN_ROLES),
        Staff: (READ_ROLES, ADMIN_ROLES),
        Guardian: (READ_ROLES, ADMIN_ROLES),
        GuardianLink: (READ_ROLES, ADMIN_ROLES),
        Enrollment: (READ_ROLES, ADMIN_ROLES),
        Notification: (READ_ROLES, {User.INSTITUTION_ADMIN}),
        Document: (READ_ROLES, ADMIN_ROLES),
        Role: ({User.INSTITUTION_ADMIN}, {User.INSTITUTION_ADMIN}),
        Permission: ({User.INSTITUTION_ADMIN}, {User.INSTITUTION_ADMIN}),
        AuditEvent: ({User.INSTITUTION_ADMIN}, {User.INSTITUTION_ADMIN}),
        AcademicPeriod: (READ_ROLES, ADMIN_ROLES),
        FeePlan: (READ_ROLES | {User.FINANCE_OFFICER}, {User.INSTITUTION_ADMIN, User.FINANCE_OFFICER}),
    }

    def get_serializer_class(self):
        return serializer_for(self.model)

    def check_role(self, roles):
        if not self.request.user.is_authenticated:
            raise PermissionDenied("Authentication is required.")
        if self.request.user.has_role(User.PLATFORM_ADMIN):
            raise PermissionDenied("Platform administrators cannot view institution records.")
        if not self.request.user.tenant_id:
            raise PermissionDenied("An institution account is required.")
        if not (self.request.user.role_codes & roles):
            raise PermissionDenied("Your role cannot access this operation.")
        if not self.user_can_access_mode():
            raise PermissionDenied("This application mode is not available for your account.")

    def user_can_access_mode(self):
        return True

    def get_model_roles(self):
        return self.model_roles[self.model]

    def get_queryset(self):
        self.allowed_read_roles, self.allowed_write_roles = self.get_model_roles()
        self.check_role(self.allowed_read_roles)
        queryset = self.model.objects.all().order_by("pk")
        tenant_id = self.request.user.tenant_id
        if tenant_id is None:
            return queryset.none()
        if any(field.name == "tenant" for field in self.model._meta.fields):
            queryset = queryset.filter(tenant_id=tenant_id)
        if self.model == Person:
            queryset = queryset.filter(tenant_id=tenant_id)
        if self.model == Staff and self.request.query_params.get("teachers_only") == "true":
            teacher_roles = (User.TEACHER, User.CLASS_TEACHER, User.SUBJECT_TEACHER)
            queryset = queryset.filter(
                Q(person__user__role__in=teacher_roles)
                | Q(person__user__additional_roles__code__in=teacher_roles),
                person__user__is_active=True,
                is_active=True,
            ).distinct()
        return self.scope_shared_queryset(queryset)

    def scope_shared_queryset(self, queryset):
        user = self.request.user
        if user.role_codes & {
            User.TEACHER, User.CLASS_TEACHER, User.SUBJECT_TEACHER,
        }:
            if self.model == Person:
                return queryset.filter(user=user)
            if self.model == Staff:
                return queryset.filter(person__user=user)
            if self.model == AcademicPeriod:
                return queryset
            if self.model == Notification:
                return queryset.filter(recipient_user=user)
            return queryset.none()
        if user.has_role(User.GUARDIAN):
            if self.model == Student:
                return queryset.filter(guardian_links__guardian__person__user=user)
            if self.model in (GuardianLink, Enrollment, Document):
                return queryset.filter(
                    student__guardian_links__guardian__person__user=user
                )
            if self.model == Person:
                return queryset.filter(
                    Q(guardian_profile__student_links__student__guardian_links__guardian__person__user=user)
                    | Q(guardian_profile__person__user=user)
                ).distinct()
        if user.role_codes & {User.PUPIL, User.UNI_STUDENT}:
            student = Student.objects.filter(user=user, tenant_id=user.tenant_id).first()
            if not student:
                return queryset.none()
            if self.model == Person:
                return queryset.filter(pk=student.person_id) if student.person_id else queryset.none()
            if self.model in (Enrollment, Document):
                return queryset.filter(student=student)
            if self.model == Notification:
                return queryset.filter(recipient_user=user)
        if self.model == Notification:
            return queryset.filter(recipient_user=user)
        return queryset

    def perform_create(self, serializer):
        self.allowed_read_roles, self.allowed_write_roles = self.get_model_roles()
        self.check_role(self.allowed_write_roles)
        if any(field.name == "tenant" for field in self.model._meta.fields):
            serializer.save(tenant=self.request.user.tenant)
        else:
            serializer.save()

    def perform_update(self, serializer):
        self.allowed_read_roles, self.allowed_write_roles = self.get_model_roles()
        self.check_role(self.allowed_write_roles)
        if getattr(serializer.instance, "tenant_id", self.request.user.tenant_id) != self.request.user.tenant_id:
            raise PermissionDenied("Cross-tenant access is not allowed.")
        serializer.save()


def register_shared_routes(router):
    for route, model in SHARED_MODELS.items():
        viewset = type(
            f"{model.__name__}ViewSet",
            (SharedModelViewSet,),
            {"model": model, "queryset": model.objects.none()},
        )
        router.register(route, viewset, basename=f"shared-{route}")
