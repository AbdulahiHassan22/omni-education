from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    AcademicPeriod,
    Application,
    Attendance,
    AuditEvent,
    Course,
    FeePlan,
    Grade,
    Invoice,
    Payment,
    Registration,
    Student,
    Tenant,
    User,
)

admin.site.register(User, UserAdmin)
admin.site.register(
    [Tenant, Application, Student, AcademicPeriod, Course, Registration, Attendance,
     Grade, FeePlan, Invoice, Payment, AuditEvent]
)
