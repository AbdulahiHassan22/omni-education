from django.contrib import admin
from django.conf import settings
from django.urls import include, path
from django.conf.urls.static import static
from rest_framework.permissions import AllowAny
from rest_framework.schemas import get_schema_view
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from core.domain import SCHOOL_MODELS, UNIVERSITY_MODELS, SchoolModelViewSet, UniversityModelViewSet
from core.shared_api import register_shared_routes
from core.views import (
    ApplicationViewSet,
    AttendanceViewSet,
    CourseViewSet,
    CurrentUserView,
    FeePlanViewSet,
    GradeViewSet,
    InstitutionAccountViewSet,
    InvoiceViewSet,
    PaymentViewSet,
    PeriodViewSet,
    PlanViewSet,
    RegistrationViewSet,
    StudentViewSet,
    TenantViewSet,
    TenantDomainViewSet,
)

router = DefaultRouter()
router.register("tenants", TenantViewSet, basename="tenant")
router.register("accounts", InstitutionAccountViewSet, basename="institution-account")
router.register("plans", PlanViewSet, basename="plan")
router.register("domains", TenantDomainViewSet, basename="tenant-domain")
router.register("admissions", ApplicationViewSet, basename="application")
router.register("students", StudentViewSet, basename="student")
router.register("periods", PeriodViewSet, basename="period")
router.register("courses", CourseViewSet, basename="course")
router.register("registrations", RegistrationViewSet, basename="registration")
router.register("attendance", AttendanceViewSet, basename="attendance")
router.register("grades", GradeViewSet, basename="grade")
router.register("fee-plans", FeePlanViewSet, basename="fee-plan")
router.register("invoices", InvoiceViewSet, basename="invoice")
router.register("payments", PaymentViewSet, basename="payment")
register_shared_routes(router)

school_router = DefaultRouter()
for route, model in SCHOOL_MODELS.items():
    viewset = type(
        f"School{model.__name__}ViewSet",
        (SchoolModelViewSet,),
        {"model": model, "queryset": model.objects.none()},
    )
    school_router.register(route, viewset, basename=f"school-{route}")

university_router = DefaultRouter()
for route, model in UNIVERSITY_MODELS.items():
    viewset = type(
        f"University{model.__name__}ViewSet",
        (UniversityModelViewSet,),
        {"model": model, "queryset": model.objects.none()},
    )
    university_router.register(route, viewset, basename=f"university-{route}")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/me/", CurrentUserView.as_view(), name="current-user"),
    path(
        "api/schema/",
        get_schema_view(
            title="OmniEducation API",
            description="Tenant-aware school and university management API.",
            version="1.0.0",
            permission_classes=[AllowAny],
        ),
        name="openapi-schema",
    ),
    path("api/auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/schools/", include(school_router.urls)),
    path("api/universities/", include(university_router.urls)),
    path("api/", include(router.urls)),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
