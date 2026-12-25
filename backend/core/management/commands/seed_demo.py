from datetime import date, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone as django_timezone

from core.models import (
    AcademicPeriod,
    Enrollment,
    FeePlan,
    Guardian,
    GuardianLink,
    Person,
    Permission,
    Role,
    Staff,
    Student,
    Tenant,
    User,
)
from schools import models as school_models
from universities import models as university_models


DEMO_PASSWORD = "DemoPass123!"


class Command(BaseCommand):
    help = "Create or update synthetic OmniEducation demo tenants, accounts, and sample records."

    @transaction.atomic
    def handle(self, *args, **options):
        school, _ = Tenant.objects.get_or_create(
            slug="demo-school",
            defaults={
                "name": "Omni Demo School",
                "mode": Tenant.SCHOOL,
                "primary_color": "#00BFFF",
            },
        )
        university, _ = Tenant.objects.get_or_create(
            slug="demo-university",
            defaults={
                "name": "Omni Demo University",
                "mode": Tenant.UNIVERSITY,
                "primary_color": "#00BFFF",
            },
        )

        role_names = dict(User.ROLES)
        roles = {
            code: Role.objects.update_or_create(
                code=code, defaults={"name": name, "is_system_role": True}
            )[0]
            for code, name in role_names.items()
        }
        permissions = {
            code: Permission.objects.update_or_create(
                code=code, defaults={"name": name}
            )[0]
            for code, name in (
                ("records.read", "Read institution records"),
                ("records.write", "Manage institution records"),
                ("finance.manage", "Manage institution finance"),
            )
        }
        roles[User.PLATFORM_ADMIN].permissions.set(permissions.values())
        roles[User.INSTITUTION_ADMIN].permissions.set(permissions.values())
        roles[User.FINANCE_OFFICER].permissions.set(
            [permissions["records.read"], permissions["finance.manage"]]
        )

        account_specs = [
            ("platform", User.PLATFORM_ADMIN, None, "Platform Administrator", ()),
            ("schooladmin", User.INSTITUTION_ADMIN, school, "School Administrator", ()),
            ("principal", User.PRINCIPAL, school, "School Principal", ()),
            ("teacher", User.TEACHER, school, "School Teacher", ()),
            ("guardian", User.GUARDIAN, school, "School Guardian", ()),
            ("schoolstudent", User.PUPIL, school, "School Pupil", ()),
            ("universityadmin", User.INSTITUTION_ADMIN, university, "University Administrator", (User.DEAN,)),
            ("lecturer", User.LECTURER, university, "University Lecturer", ()),
            ("universitystudent", User.UNI_STUDENT, university, "University Student", ()),
            ("finance", User.FINANCE_OFFICER, school, "School Finance Officer", ()),
            ("universityfinance", User.FINANCE_OFFICER, university, "University Finance Officer", ()),
        ]
        users = {}
        for username, role_code, tenant, full_name, additional_role_codes in account_specs:
            user, _ = User.objects.get_or_create(
                username=username,
                defaults={
                    "role": role_code,
                    "tenant": tenant,
                    "email": f"{username}@example.test",
                },
            )
            user.role = role_code
            user.tenant = tenant
            user.email = f"{username}@example.test"
            user.set_password(DEMO_PASSWORD)
            user.save()
            user.additional_roles.set([roles[code] for code in additional_role_codes])
            person, _ = Person.objects.get_or_create(
                tenant=tenant,
                email=user.email,
                defaults={"full_name": full_name},
            )
            user.person = person
            user.save(update_fields=["person"])
            users[username] = user

        staff_by_username = {}
        for username, tenant, employee_id, title in (
            ("principal", school, "DEMO-S-001", "Principal"),
            ("teacher", school, "DEMO-T-001", "Teacher"),
            ("lecturer", university, "DEMO-U-001", "Lecturer"),
            ("universityadmin", university, "DEMO-U-002", "Dean"),
        ):
            staff_by_username[username], _ = Staff.objects.update_or_create(
                tenant=tenant,
                employee_id=employee_id,
                defaults={
                    "person": users[username].person,
                    "job_title": title,
                    "is_active": True,
                },
            )

        guardian, _ = Guardian.objects.update_or_create(
            person=users["guardian"].person,
            defaults={"tenant": school},
        )

        today = django_timezone.localdate()
        year = today.year
        school_period, _ = AcademicPeriod.objects.update_or_create(
            tenant=school,
            name=f"{year} School Year",
            defaults={
                "mode": Tenant.SCHOOL,
                "academic_year": str(year),
                "starts_on": date(year, 1, 1),
                "ends_on": date(year, 12, 31),
                "is_current": True,
                "is_active": True,
            },
        )
        university_period, _ = AcademicPeriod.objects.update_or_create(
            tenant=university,
            name=f"{year} Semester 1",
            defaults={
                "mode": Tenant.UNIVERSITY,
                "academic_year": str(year),
                "starts_on": date(year, 1, 1),
                "ends_on": date(year, 6, 30),
                "is_current": True,
                "is_active": True,
            },
        )

        school_student, _ = Student.objects.update_or_create(
            tenant=school,
            student_id="SCH-1001",
            defaults={
                "person": users["schoolstudent"].person,
                "full_name": "Amina Demo",
                "email": users["schoolstudent"].email,
                "mode": Tenant.SCHOOL,
                "level": "Grade 8",
                "admission_date": date(year, 1, 1),
                "guardian": users["guardian"],
                "user": users["schoolstudent"],
                "enrollment_history": [{"event": "enrolled", "period": school_period.name}],
            },
        )
        GuardianLink.objects.update_or_create(
            guardian=guardian,
            student=school_student,
            defaults={"tenant": school, "relationship": "guardian", "is_primary": True},
        )

        university_student, _ = Student.objects.update_or_create(
            tenant=university,
            student_id="UNI-2001",
            defaults={
                "person": users["universitystudent"].person,
                "full_name": "Noah Demo",
                "email": users["universitystudent"].email,
                "mode": Tenant.UNIVERSITY,
                "level": "Computer Science",
                "program_code": "BSCS",
                "admission_date": date(year, 1, 1),
                "user": users["universitystudent"],
                "enrollment_history": [{"event": "enrolled", "period": university_period.name}],
            },
        )
        for tenant, period, student in (
            (school, school_period, school_student),
            (university, university_period, university_student),
        ):
            Enrollment.objects.update_or_create(
                tenant=tenant,
                student=student,
                academic_period=period,
                defaults={"status": "enrolled"},
            )

        for tenant, period, student, mode, fee_name, amount in (
            (school, school_period, school_student, Tenant.SCHOOL, "Term fees", Decimal("1200.00")),
            (university, university_period, university_student, Tenant.UNIVERSITY, "Semester tuition", Decimal("2400.00")),
        ):
            FeePlan.objects.update_or_create(
                tenant=tenant,
                name=fee_name,
                defaults={
                    "mode": mode,
                    "academic_period": period,
                    "amount": amount,
                    "target_level_or_program": student.level,
                },
            )

        self.seed_school_records(
            school,
            school_period,
            school_student,
            staff_by_username["teacher"],
        )
        self.seed_university_records(
            university,
            university_period,
            university_student,
            staff_by_username["lecturer"],
            staff_by_username["universityadmin"],
            year,
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo tenants, role accounts, and sample records are ready. Password: {DEMO_PASSWORD}"
            )
        )

    def seed_school_records(self, tenant, period, student, teacher):
        grade, _ = school_models.GradeLevel.objects.update_or_create(
            tenant=tenant,
            name="Grade 8",
            defaults={"sequence_order": 8, "is_final_grade": False},
        )
        section, _ = school_models.ClassSection.objects.update_or_create(
            tenant=tenant,
            academic_year=period.academic_year,
            grade_level=grade,
            name="8A",
            defaults={"homeroom_teacher": teacher, "capacity": 30},
        )
        school_models.PupilClassPlacement.objects.update_or_create(
            tenant=tenant,
            pupil=student,
            academic_year=period.academic_year,
            defaults={
                "class_section": section,
                "status": school_models.PupilClassPlacement.ACTIVE,
            },
        )
        subject, _ = school_models.Subject.objects.update_or_create(
            tenant=tenant,
            code="MATH-8",
            defaults={"name": "Mathematics"},
        )
        school_models.ClassAssignment.objects.update_or_create(
            tenant=tenant,
            class_section=section,
            subject=subject,
            defaults={"teacher": teacher},
        )
        timetable_period, _ = school_models.TimetablePeriod.objects.update_or_create(
            tenant=tenant,
            period_index=1,
            defaults={
                "name": "Period 1",
                "start_time": time(7, 30),
                "end_time": time(8, 30),
            },
        )
        school_models.SchoolTimetable.objects.update_or_create(
            tenant=tenant,
            class_section=section,
            subject=subject,
            teacher=teacher,
            school_period=timetable_period,
            day_of_week=0,
            defaults={
                "room": "Room 8",
            },
        )
        assessment, _ = school_models.SchoolAssessment.objects.update_or_create(
            tenant=tenant,
            class_section=section,
            subject=subject,
            academic_period=period,
            title="Term 1 Mathematics Quiz",
            defaults={
                "category": school_models.SchoolAssessment.QUIZ,
                "max_score": Decimal("100"),
                "weight_percent": Decimal("100"),
                "created_by": teacher,
            },
        )
        school_models.SchoolMark.objects.update_or_create(
            tenant=tenant,
            assessment=assessment,
            pupil=student,
            defaults={"score": Decimal("88"), "entered_by": teacher.person.user},
        )
        school_models.PupilAttendance.objects.get_or_create(
            tenant=tenant,
            pupil=student,
            class_section=section,
            date=period.starts_on,
            subject=None,
            defaults={
                "academic_period": period,
                "status": school_models.PupilAttendance.PRESENT,
                "recorded_by": teacher.person.user,
            },
        )

    def seed_university_records(self, tenant, period, student, lecturer, dean, year):
        faculty, _ = university_models.Faculty.objects.update_or_create(
            tenant=tenant,
            code="SCI",
            defaults={"name": "Faculty of Science", "dean": dean},
        )
        department, _ = university_models.Department.objects.update_or_create(
            tenant=tenant,
            code="CS",
            defaults={"faculty": faculty, "name": "Computer Science", "head": lecturer},
        )
        program, _ = university_models.Program.objects.update_or_create(
            tenant=tenant,
            code="BSCS",
            defaults={
                "department": department,
                "name": "Bachelor of Computer Science",
                "degree_type": "Bachelor",
                "total_required_credits": 120,
            },
        )
        university_models.Curriculum.objects.update_or_create(
            tenant=tenant,
            program=program,
            version_year=year,
            defaults={"is_active": True},
        )
        course, _ = university_models.Course.objects.update_or_create(
            tenant=tenant,
            code="CS-101",
            defaults={
                "department": department,
                "title": "Introduction to Computing",
                "credit_hours": 3,
            },
        )
        now = django_timezone.now()
        semester, _ = university_models.Semester.objects.update_or_create(
            tenant=tenant,
            academic_period=period,
            defaults={
                "registration_open": now - timedelta(days=1),
                "add_drop_deadline": now + timedelta(days=30),
                "min_credits": 1,
                "max_credits": 18,
            },
        )
        offering, _ = university_models.CourseOffering.objects.update_or_create(
            tenant=tenant,
            semester=semester,
            course=course,
            section_code="A",
            defaults={
                "lecturer": lecturer,
                "capacity": 30,
                "day_of_week": 1,
                "start_time": time(10, 0),
                "end_time": time(11, 30),
                "room": "Science 101",
            },
        )
        university_models.CourseRegistration.objects.update_or_create(
            tenant=tenant,
            student=student,
            course_offering=offering,
            semester=semester,
            defaults={"status": university_models.CourseRegistration.REGISTERED},
        )
