import os
import runpy
from datetime import date, time
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from config import settings as project_settings
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from .models import (
    AcademicPeriod,
    Application,
    Course,
    Invoice,
    Payment,
    Plan,
    Person,
    Registration,
    Staff,
    Student,
    Tenant,
    TenantDomain,
    User,
)


class DeploymentSettingsTests(SimpleTestCase):
    def test_static_and_media_roots_can_be_configured(self):
        with TemporaryDirectory() as directory:
            static_root = Path(directory) / "static"
            media_root = Path(directory) / "media"
            with patch.dict(os.environ, {
                "DJANGO_STATIC_ROOT": str(static_root),
                "DJANGO_MEDIA_ROOT": str(media_root),
            }):
                settings = runpy.run_path(project_settings.__file__)
        self.assertEqual(settings["STATIC_ROOT"], static_root)
        self.assertEqual(settings["MEDIA_ROOT"], media_root)


class UniversityAdmissionTests(TestCase):
    def setUp(self):
        from universities.models import Department, Faculty, Program

        temporary_storage = TemporaryDirectory()
        self.addCleanup(temporary_storage.cleanup)
        override = override_settings(PRIVATE_ADMISSION_ROOT=temporary_storage.name)
        override.enable()
        self.addCleanup(override.disable)

        self.tenant = Tenant.objects.create(
            name="University", slug="university-admissions", mode=Tenant.UNIVERSITY
        )
        self.admin = User.objects.create_user(
            username="university-manager", password="secret",
            tenant=self.tenant, role=User.INSTITUTION_ADMIN,
        )
        faculty = Faculty.objects.create(tenant=self.tenant, code="F", name="Faculty")
        department = Department.objects.create(
            tenant=self.tenant, faculty=faculty, code="D", name="Department"
        )
        Program.objects.create(
            tenant=self.tenant, department=department, code="CS", name="Computing",
            total_required_credits=120,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def application_data(self):
        return {
            "first_name": "Amina",
            "middle_name": "Ahmed",
            "last_name": "Ali",
            "mother_name": "Mother Example",
            "applicant_phone": "555-0101",
            "email": "amina@example.test",
            "requested_level": "Computing",
            "admission_photo": SimpleUploadedFile("photo.png", b"\x89PNG\r\n\x1a\nphoto"),
            "high_school_certificate": SimpleUploadedFile("certificate.pdf", b"%PDF-1.4 certificate"),
            "high_school_transcript": SimpleUploadedFile("transcript.pdf", b"%PDF-1.4 transcript"),
        }

    def test_create_requires_complete_fields_valid_files_and_tenant_program(self):
        response = self.client.post("/api/admissions/", {}, format="multipart")
        self.assertEqual(response.status_code, 400)
        for field in ("middle_name", "mother_name", "applicant_phone", "admission_photo",
                      "high_school_certificate", "high_school_transcript", "requested_level"):
            self.assertIn(field, response.data)
        data = self.application_data()
        data["requested_level"] = "Not a program"
        data["high_school_certificate"] = SimpleUploadedFile("certificate.pdf", b"not a pdf")
        response = self.client.post("/api/admissions/", data, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertIn("high_school_certificate", response.data)
        data = self.application_data()
        data["requested_level"] = "Not a program"
        response = self.client.post("/api/admissions/", data, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertIn("requested_level", response.data)

    def test_approval_creates_student_login_once_and_supports_password_reset(self):
        created = self.client.post("/api/admissions/", self.application_data(), format="multipart")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["applicant_name"], "Amina Ahmed Ali")
        self.assertTrue(created.data["has_high_school_certificate"])
        self.assertNotIn("high_school_certificate", created.data)
        application_id = created.data["id"]
        response = self.client.post(
            f"/api/admissions/{application_id}/decide/", {"status": "approved"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response["Cache-Control"], "no-store")
        username, password = response.data["username"], response.data["temporary_password"]
        student = Student.objects.get(user__username=username)
        self.assertEqual(student.user.role, User.UNI_STUDENT)
        self.assertEqual(student.person.middle_name, "Ahmed")
        self.assertEqual(student.level, "Computing")
        self.assertTrue(student.user.check_password(password))
        login = APIClient().post(
            "/api/auth/token/", {"username": username, "password": password}, format="json"
        )
        self.assertEqual(login.status_code, 200)
        self.assertIn("access", login.data)
        listed = self.client.get(f"/api/admissions/{application_id}/")
        self.assertNotIn("temporary_password", listed.data)
        self.assertEqual(
            self.client.post(
                f"/api/admissions/{application_id}/decide/", {"status": "approved"}, format="json"
            ).status_code,
            400,
        )
        self.assertEqual(Student.objects.filter(tenant=self.tenant).count(), 1)
        account = self.client.patch(
            f"/api/accounts/{student.user_id}/", {"password": "ReplacementPassword123!"}, format="json"
        )
        self.assertEqual(account.status_code, 200, account.data)
        student.user.refresh_from_db()
        self.assertTrue(student.user.check_password("ReplacementPassword123!"))

    def test_documents_are_private_and_rejection_creates_no_account(self):
        created = self.client.post("/api/admissions/", self.application_data(), format="multipart")
        self.assertEqual(created.status_code, 201, created.data)
        application_id = created.data["id"]
        application = Application.objects.get(pk=application_id)
        with self.assertRaises(ValueError):
            _ = application.high_school_certificate.url
        url = f"/api/admissions/{application_id}/document/?kind=high_school_certificate"
        downloaded = self.client.get(url)
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(b"".join(downloaded.streaming_content), b"%PDF-1.4 certificate")
        self.assertEqual(APIClient().get(url).status_code, 401)
        dean = User.objects.create_user(
            username="dean-admissions", password="secret", tenant=self.tenant, role=User.DEAN
        )
        other_tenant = Tenant.objects.create(
            name="Other university", slug="other-university-admissions", mode=Tenant.UNIVERSITY
        )
        outsider = User.objects.create_user(
            username="other-manager", password="secret", tenant=other_tenant,
            role=User.INSTITUTION_ADMIN,
        )
        for user, expected in ((dean, 403), (outsider, 404)):
            client = APIClient()
            client.force_authenticate(user)
            self.assertEqual(client.get(url).status_code, expected)
            self.assertEqual(
                client.post(f"/api/admissions/{application_id}/decide/", {"status": "approved"}).status_code,
                expected,
            )
        rejected = self.client.post(
            f"/api/admissions/{application_id}/decide/", {"status": "rejected"}, format="json"
        )
        self.assertEqual(rejected.status_code, 200)
        self.assertNotIn("temporary_password", rejected.data)
        self.assertFalse(Student.objects.filter(tenant=self.tenant).exists())
        self.assertFalse(User.objects.filter(tenant=self.tenant, role=User.UNI_STUDENT).exists())


class TenantAndWorkflowTests(TestCase):
    def setUp(self):
        self.school = Tenant.objects.create(name="School A", slug="school-a", mode=Tenant.SCHOOL)
        self.other = Tenant.objects.create(name="School B", slug="school-b", mode=Tenant.SCHOOL)
        self.admin = User.objects.create_user(
            username="admin-a", password="secret", tenant=self.school, role=User.INSTITUTION_ADMIN
        )
        self.other_student = Student.objects.create(
            tenant=self.other, student_id="X1", full_name="Other Student", mode=Tenant.SCHOOL
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def test_tenant_scoped_student_list_excludes_other_institution(self):
        response = self.client.get("/api/students/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_cross_tenant_student_is_not_retrievable(self):
        response = self.client.get(f"/api/students/{self.other_student.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_university_registration_rejects_non_university_student(self):
        period = AcademicPeriod.objects.create(
            tenant=self.school, mode=Tenant.SCHOOL, name="Term 1",
            starts_on=date(2026, 1, 1), ends_on=date(2026, 6, 1),
        )
        course = Course.objects.create(
            tenant=self.school, code="M1", title="Math", mode=Tenant.SCHOOL, credits=1
        )
        pupil = Student.objects.create(
            tenant=self.school, student_id="P1", full_name="Pupil", mode=Tenant.SCHOOL
        )
        response = self.client.post(
            "/api/registrations/",
            {"student": pupil.pk, "course": course.pk, "period": period.pk},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Registration.objects.exists())

    def test_admission_approval_creates_student(self):
        application = Application.objects.create(
            tenant=self.school,
            applicant_name="New Pupil",
            email="pupil@example.test",
            mode=Tenant.SCHOOL,
            requested_level="Grade 4",
        )
        response = self.client.post(f"/api/admissions/{application.pk}/decide/", {"status": "approved"})
        self.assertEqual(response.status_code, 200)
        student = Student.objects.get(tenant=self.school, email="pupil@example.test")
        self.assertEqual(student.level, "")
        self.assertEqual(student.mode, Tenant.SCHOOL)
        self.assertFalse(student.class_placements.exists())

    def test_school_admissions_capture_pupil_details_and_require_transfer_letter(self):
        from .models import Document, GuardianLink

        rejected_transfer = self.client.post(
            "/api/admissions/",
            {
                "first_name": "Amina",
                "last_name": "Example",
                "admission_type": "transfer",
            },
            format="multipart",
        )
        self.assertEqual(rejected_transfer.status_code, 400)
        self.assertIn("transfer_letter", rejected_transfer.data)

        new_application = self.client.post(
            "/api/admissions/",
            {
                "first_name": "New",
                "middle_name": "First",
                "last_name": "Pupil",
                "admission_type": "new",
            },
            format="multipart",
        )
        self.assertEqual(new_application.status_code, 201)
        self.assertEqual(new_application.data["applicant_name"], "New First Pupil")
        self.assertEqual(new_application.data["requested_level"], "")

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            transfer_application = self.client.post(
                "/api/admissions/",
                {
                    "first_name": "Transfer",
                    "middle_name": "Middle",
                    "last_name": "Pupil",
                    "applicant_phone": "+1-555-0101",
                    "father_name": "Father Example",
                    "father_phone": "+1-555-0102",
                    "mother_name": "Mother Example",
                    "mother_phone": "+1-555-0103",
                    "admission_type": "transfer",
                    "profile_picture": SimpleUploadedFile(
                        "pupil.png",
                        b"\x89PNG\r\n\x1a\nprofile",
                        content_type="image/png",
                    ),
                    "transfer_letter": SimpleUploadedFile(
                        "transfer.pdf",
                        b"%PDF-1.4 transfer record",
                        content_type="application/pdf",
                    ),
                },
                format="multipart",
            )
            self.assertEqual(transfer_application.status_code, 201)
            self.assertEqual(transfer_application.data["applicant_name"], "Transfer Middle Pupil")
            self.assertEqual(transfer_application.data["requested_level"], "")

            decision = self.client.post(
                f"/api/admissions/{transfer_application.data['id']}/decide/",
                {"status": "approved"},
            )
            self.assertEqual(decision.status_code, 200)
            student = Student.objects.get(full_name="Transfer Middle Pupil")
            self.assertEqual(student.level, "")
            self.assertEqual(student.person.first_name, "Transfer")
            self.assertEqual(student.person.middle_name, "Middle")
            self.assertTrue(student.person.profile_picture.name)
            self.assertEqual(
                set(student.guardian_links.values_list("relationship", flat=True)),
                {"father", "mother"},
            )
            self.assertEqual(
                Document.objects.filter(
                    owner_student=student,
                    doc_type="transfer_letter",
                ).count(),
                1,
            )

    def test_student_creation_generates_id_when_user_does_not_enter_one(self):
        response = self.client.post(
            "/api/students/",
            {
                "full_name": "Generated Student",
                "level": "Grade 3",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        student = Student.objects.get(full_name="Generated Student")
        self.assertRegex(student.student_id, r"^SCH-[A-F0-9]{8}$")
        self.assertEqual(response.data["student_id"], student.student_id)

    def test_academic_period_mode_is_derived_from_tenant(self):
        response = self.client.post(
            "/api/periods/",
            {
                "name": "Term 1",
                "academic_year": "2026-2027",
                "starts_on": "2026-01-05",
                "ends_on": "2026-04-10",
                "mode": Tenant.UNIVERSITY,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        period = AcademicPeriod.objects.get(name="Term 1")
        self.assertEqual(period.mode, Tenant.SCHOOL)
        self.assertEqual(response.data["mode"], Tenant.SCHOOL)

        university = Tenant.objects.create(
            name="University A", slug="university-a", mode=Tenant.UNIVERSITY
        )
        university_admin = User.objects.create_user(
            username="university-admin",
            password="secret",
            tenant=university,
            role=User.INSTITUTION_ADMIN,
        )
        university_client = APIClient()
        university_client.force_authenticate(university_admin)
        university_response = university_client.post(
            "/api/periods/",
            {
                "name": "Semester 1",
                "academic_year": "2026-2027",
                "starts_on": "2026-01-05",
                "ends_on": "2026-04-10",
            },
            format="json",
        )
        self.assertEqual(university_response.status_code, 201)
        self.assertEqual(university_response.data["mode"], Tenant.UNIVERSITY)

    def test_fee_plan_mode_is_derived_from_tenant(self):
        response = self.client.post(
            "/api/fee-plans/",
            {
                "name": "School fee plan",
                "amount": "100.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["mode"], Tenant.SCHOOL)

    def test_class_section_can_be_created_without_a_section_name_and_with_a_teacher(self):
        from schools.models import ClassSection, GradeLevel

        grade = GradeLevel.objects.create(
            tenant=self.school,
            name="Grade 8",
            sequence_order=8,
        )
        teacher_person = Person.objects.create(
            tenant=self.school,
            full_name="Grade 8 Teacher",
            email="grade8.teacher@example.test",
        )
        User.objects.create_user(
            username="grade8-teacher-account",
            password="secret",
            tenant=self.school,
            person=teacher_person,
            role=User.TEACHER,
        )
        teacher = Staff.objects.create(
            tenant=self.school,
            person=teacher_person,
            employee_id="T-G8",
            job_title="Class Teacher",
        )

        response = self.client.post(
            "/api/schools/class-sections/",
            {
                "grade_level": grade.pk,
                "academic_year": "2026-2027",
                "name": "",
                "homeroom_teacher": teacher.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        section = ClassSection.objects.get(pk=response.data["id"])
        self.assertEqual(section.name, "")
        self.assertEqual(section.homeroom_teacher, teacher)

        unassigned_grade = GradeLevel.objects.create(
            tenant=self.school,
            name="Grade 9",
            sequence_order=9,
        )
        unassigned_response = self.client.post(
            "/api/schools/class-sections/",
            {
                "grade_level": unassigned_grade.pk,
                "academic_year": "2026-2027",
                "name": "",
                "homeroom_teacher": None,
            },
            format="json",
        )
        self.assertEqual(unassigned_response.status_code, 201)
        self.assertIsNone(
            ClassSection.objects.get(pk=unassigned_response.data["id"]).homeroom_teacher
        )

        principal_person = Person.objects.create(
            tenant=self.school,
            full_name="School Principal",
            email="principal.section@example.test",
        )
        User.objects.create_user(
            username="principal-section-account",
            password="secret",
            tenant=self.school,
            person=principal_person,
            role=User.PRINCIPAL,
        )
        principal_staff = Staff.objects.create(
            tenant=self.school,
            person=principal_person,
            employee_id="P-SECTION",
            job_title="Principal",
        )
        invalid_teacher_response = self.client.post(
            "/api/schools/class-sections/",
            {
                "grade_level": unassigned_grade.pk,
                "academic_year": "2026-2027",
                "name": "Principal supervised",
                "homeroom_teacher": principal_staff.pk,
            },
            format="json",
        )
        self.assertEqual(invalid_teacher_response.status_code, 400)

    def test_school_period_setup_and_timetable_slot_conflicts(self):
        from schools.models import (
            ClassSection,
            GradeLevel,
            PupilClassPlacement,
            TimetablePeriod,
            SchoolTimetable,
            Subject,
        )

        grade = GradeLevel.objects.create(
            tenant=self.school, name="Timetable Grade", sequence_order=1
        )
        first_class = ClassSection.objects.create(
            tenant=self.school,
            grade_level=grade,
            academic_year="2026-2027",
            name="Blue",
        )
        second_class = ClassSection.objects.create(
            tenant=self.school,
            grade_level=grade,
            academic_year="2026-2027",
            name="Gold",
        )
        subject = Subject.objects.create(
            tenant=self.school, code="TIME-MATH", name="Mathematics"
        )
        teacher_person = Person.objects.create(
            tenant=self.school,
            full_name="Timetable Teacher",
            email="timetable.teacher@example.test",
        )
        User.objects.create_user(
            username="timetable-teacher",
            password="secret",
            tenant=self.school,
            person=teacher_person,
            role=User.TEACHER,
        )
        teacher = Staff.objects.create(
            tenant=self.school,
            person=teacher_person,
            employee_id="T-TIME",
            job_title="Teacher",
        )
        first_class.homeroom_teacher = teacher
        first_class.save(update_fields=["homeroom_teacher"])

        other_teacher_person = Person.objects.create(
            tenant=self.school,
            full_name="Another Timetable Teacher",
            email="another.timetable.teacher@example.test",
        )
        other_teacher_user = User.objects.create_user(
            username="another-timetable-teacher",
            password="secret",
            tenant=self.school,
            person=other_teacher_person,
            role=User.TEACHER,
        )
        other_teacher = Staff.objects.create(
            tenant=self.school,
            person=other_teacher_person,
            employee_id="T-TIME-2",
            job_title="Teacher",
        )
        other_subject = Subject.objects.create(
            tenant=self.school, code="TIME-SCI", name="Science"
        )
        configured_periods = []
        for name, period_index, start_time, end_time in (
            ("Morning lesson", 1, "07:45", "08:25"),
            ("Late morning", 2, "08:35", "09:20"),
            ("Final lesson", 7, "14:00", "14:35"),
        ):
            response = self.client.post(
                "/api/schools/timetable-periods/",
                {
                    "name": name,
                    "period_index": period_index,
                    "start_time": start_time,
                    "end_time": end_time,
                },
                format="json",
            )
            self.assertEqual(response.status_code, 201)
            configured_periods.append(response.data)
        period_one, period_two, period_seven = configured_periods
        self.assertEqual(period_one["start_time"], "07:45:00")
        invalid_period_time = self.client.post(
            "/api/schools/timetable-periods/",
            {
                "name": "Invalid time range",
                "period_index": 3,
                "start_time": "10:00",
                "end_time": "09:30",
            },
            format="json",
        )
        self.assertEqual(invalid_period_time.status_code, 400)
        self.assertIn("end_time", invalid_period_time.data)
        duplicate_period_index = self.client.post(
            "/api/schools/timetable-periods/",
            {
                "name": "Duplicate period",
                "period_index": 1,
                "start_time": "10:00",
                "end_time": "10:30",
            },
            format="json",
        )
        self.assertEqual(duplicate_period_index.status_code, 400)
        other_school_period = TimetablePeriod.objects.create(
            tenant=self.other,
            name="Other school's period",
            period_index=1,
            start_time=time(7, 30),
            end_time=time(8, 30),
        )
        first_lesson = {
            "class_section": first_class.pk,
            "subject": subject.pk,
            "teacher": teacher.pk,
            "day_of_week": 0,
            "school_period": period_one["id"],
        }

        created = self.client.post(
            "/api/schools/timetable/", first_lesson, format="json"
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["school_period"], period_one["id"])

        teacher_client = APIClient()
        teacher_client.force_authenticate(
            User.objects.get(username="timetable-teacher")
        )
        teacher_timetable = teacher_client.get("/api/schools/timetable/")
        teacher_classes = teacher_client.get("/api/schools/class-sections/")
        teacher_subjects = teacher_client.get("/api/schools/subjects/")
        self.assertEqual([row["id"] for row in teacher_timetable.data["results"]], [created.data["id"]])
        self.assertEqual([row["id"] for row in teacher_classes.data["results"]], [first_class.pk])
        self.assertEqual([row["id"] for row in teacher_subjects.data["results"]], [subject.pk])
        self.assertEqual(
            {row["id"] for row in teacher_client.get("/api/schools/timetable-periods/").data["results"]},
            {period["id"] for period in configured_periods},
        )
        denied_period_create = teacher_client.post(
            "/api/schools/timetable-periods/",
            {
                "name": "Teacher-created",
                "period_index": 3,
                "start_time": "09:30",
                "end_time": "10:00",
            },
            format="json",
        )
        self.assertEqual(denied_period_create.status_code, 403)

        pupil_user = User.objects.create_user(
            username="timetable-pupil",
            password="secret",
            tenant=self.school,
            role=User.PUPIL,
        )
        pupil = Student.objects.create(
            tenant=self.school,
            user=pupil_user,
            student_id="P-TIME",
            full_name="Timetable Pupil",
            mode=Tenant.SCHOOL,
        )
        PupilClassPlacement.objects.create(
            tenant=self.school,
            pupil=pupil,
            class_section=first_class,
            academic_year="2026-2027",
        )
        pupil_client = APIClient()
        pupil_client.force_authenticate(pupil_user)
        pupil_timetable = pupil_client.get("/api/schools/timetable/")
        pupil_subjects = pupil_client.get("/api/schools/subjects/")
        self.assertEqual([row["id"] for row in pupil_timetable.data["results"]], [created.data["id"]])
        self.assertEqual([row["id"] for row in pupil_subjects.data["results"]], [subject.pk])

        invalid_period = self.client.post(
            "/api/schools/timetable/",
            {**first_lesson, "school_period": 999999},
            format="json",
        )
        self.assertEqual(invalid_period.status_code, 400)
        self.assertIn("school_period", invalid_period.data)
        cross_tenant_period = self.client.post(
            "/api/schools/timetable/",
            {**first_lesson, "school_period": other_school_period.pk},
            format="json",
        )
        self.assertEqual(cross_tenant_period.status_code, 400)

        class_conflict = self.client.post(
            "/api/schools/timetable/", first_lesson, format="json"
        )
        self.assertEqual(class_conflict.status_code, 400)
        self.assertIn("school_period", class_conflict.data)

        teacher_conflict = self.client.post(
            "/api/schools/timetable/",
            {**first_lesson, "class_section": second_class.pk},
            format="json",
        )
        self.assertEqual(teacher_conflict.status_code, 400)
        self.assertIn("teacher", teacher_conflict.data)

        self.assertEqual(SchoolTimetable.objects.count(), 1)

        other_class_same_period = self.client.post(
            "/api/schools/timetable/",
            {
                **first_lesson,
                "class_section": second_class.pk,
                "subject": other_subject.pk,
                "teacher": other_teacher.pk,
            },
            format="json",
        )
        self.assertEqual(other_class_same_period.status_code, 201)
        other_teacher_same_class = self.client.post(
            "/api/schools/timetable/",
            {
                **first_lesson,
                "day_of_week": 1,
                "school_period": period_two["id"],
                "subject": other_subject.pk,
                "teacher": other_teacher.pk,
            },
            format="json",
        )
        self.assertEqual(other_teacher_same_class.status_code, 201)
        seventh_period = self.client.post(
            "/api/schools/timetable/",
            {
                **first_lesson,
                "class_section": second_class.pk,
                "school_period": period_seven["id"],
                "subject": other_subject.pk,
                "teacher": other_teacher.pk,
            },
            format="json",
        )
        self.assertEqual(seventh_period.status_code, 201)

        teacher_timetable = teacher_client.get("/api/schools/timetable/")
        teacher_subjects = teacher_client.get("/api/schools/subjects/")
        self.assertEqual(
            [row["id"] for row in teacher_timetable.data["results"]],
            [created.data["id"]],
        )
        self.assertEqual(
            {row["id"] for row in teacher_subjects.data["results"]},
            {subject.pk, other_subject.pk},
        )
        pupil_timetable = pupil_client.get("/api/schools/timetable/")
        pupil_subjects = pupil_client.get("/api/schools/subjects/")
        self.assertEqual(
            {row["id"] for row in pupil_timetable.data["results"]},
            {created.data["id"], other_teacher_same_class.data["id"]},
        )
        self.assertEqual(
            {row["id"] for row in pupil_subjects.data["results"]},
            {subject.pk, other_subject.pk},
        )

    def test_teacher_lookup_excludes_non_teacher_staff(self):
        teacher_names = {"Teacher", "Class Teacher", "Subject Teacher"}
        for username, role, full_name, employee_id in (
            ("teacher-lookup", User.TEACHER, "Teacher", "T-LOOKUP-0"),
            ("class-teacher-lookup", User.CLASS_TEACHER, "Class Teacher", "T-LOOKUP-1"),
            ("subject-teacher-lookup", User.SUBJECT_TEACHER, "Subject Teacher", "T-LOOKUP-2"),
            ("principal-lookup", User.PRINCIPAL, "Principal", "T-LOOKUP-3"),
            ("finance-lookup", User.FINANCE_OFFICER, "Finance Officer", "T-LOOKUP-4"),
        ):
            person = Person.objects.create(
                tenant=self.school,
                full_name=full_name,
                email=f"{username}@example.test",
            )
            User.objects.create_user(
                username=username,
                password="secret",
                tenant=self.school,
                person=person,
                role=role,
            )
            Staff.objects.create(
                tenant=self.school,
                person=person,
                employee_id=employee_id,
                job_title=full_name,
            )

        response = self.client.get("/api/staff/?teachers_only=true")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {row["person_name"] for row in response.data["results"]},
            teacher_names,
        )

    def test_teacher_class_and_subject_roles_follow_assignments(self):
        from schools.models import ClassAssignment, ClassSection, GradeLevel, Subject

        person = Person.objects.create(
            tenant=self.school,
            full_name="Assigned Teacher",
            email="assigned.teacher@example.test",
        )
        teacher_user = User.objects.create_user(
            username="assigned-teacher",
            password="secret",
            tenant=self.school,
            person=person,
            role=User.TEACHER,
        )
        teacher = Staff.objects.create(
            tenant=self.school,
            person=person,
            employee_id="T-ASSIGNED",
            job_title="Teacher",
        )
        self.assertNotIn(User.CLASS_TEACHER, teacher_user.role_codes)
        self.assertNotIn(User.SUBJECT_TEACHER, teacher_user.role_codes)

        grade = GradeLevel.objects.create(
            tenant=self.school,
            name="Grade 8",
            sequence_order=8,
        )
        section = ClassSection.objects.create(
            tenant=self.school,
            grade_level=grade,
            academic_year="2026-2027",
            name="",
            homeroom_teacher=teacher,
        )
        teacher_user.refresh_from_db()
        self.assertTrue(teacher_user.has_role(User.CLASS_TEACHER))
        self.assertFalse(teacher_user.has_role(User.SUBJECT_TEACHER))

        subject = Subject.objects.create(
            tenant=self.school,
            code="ENG-8",
            name="English",
        )
        ClassAssignment.objects.create(
            tenant=self.school,
            class_section=section,
            subject=subject,
            teacher=teacher,
        )
        teacher_user.refresh_from_db()
        self.assertTrue(teacher_user.has_role(User.CLASS_TEACHER))
        self.assertTrue(teacher_user.has_role(User.SUBJECT_TEACHER))

        teacher_client = APIClient()
        teacher_client.force_authenticate(teacher_user)
        sections = teacher_client.get("/api/schools/class-sections/")
        self.assertEqual(sections.status_code, 200)
        self.assertEqual([row["id"] for row in sections.data["results"]], [section.pk])

    def test_subject_teacher_only_sees_assigned_subjects_and_class_rosters(self):
        from schools.models import (
            ClassAssignment,
            ClassSection,
            GradeLevel,
            PupilClassPlacement,
            SchoolTimetable,
            Subject,
            TimetablePeriod,
        )

        teacher_person = Person.objects.create(
            tenant=self.school, full_name="Subject Teacher", email="subject@example.test"
        )
        teacher_user = User.objects.create_user(
            username="subject-teacher",
            password="secret",
            tenant=self.school,
            person=teacher_person,
            role=User.TEACHER,
        )
        teacher = Staff.objects.create(
            tenant=self.school,
            person=teacher_person,
            employee_id="T-SUBJECT",
            job_title="Teacher",
        )
        other_person = Person.objects.create(
            tenant=self.school, full_name="Another Teacher", email="another@example.test"
        )
        other_teacher = Staff.objects.create(
            tenant=self.school,
            person=other_person,
            employee_id="T-OTHER",
            job_title="Teacher",
        )
        grade_one = GradeLevel.objects.create(
            tenant=self.school, name="Grade 1", sequence_order=1
        )
        grade_two = GradeLevel.objects.create(
            tenant=self.school, name="Grade 2", sequence_order=2
        )
        section_one = ClassSection.objects.create(
            tenant=self.school,
            grade_level=grade_one,
            academic_year="2026-2027",
            name="Blue",
        )
        section_two = ClassSection.objects.create(
            tenant=self.school,
            grade_level=grade_two,
            academic_year="2026-2027",
            name="Gold",
        )
        subject_one = Subject.objects.create(
            tenant=self.school, code="ENG-1", name="English"
        )
        subject_two = Subject.objects.create(
            tenant=self.school, code="SCI-2", name="Science"
        )
        ClassAssignment.objects.create(
            tenant=self.school,
            class_section=section_one,
            subject=subject_one,
            teacher=teacher,
        )
        ClassAssignment.objects.create(
            tenant=self.school,
            class_section=section_two,
            subject=subject_two,
            teacher=other_teacher,
        )
        period = AcademicPeriod.objects.create(
            tenant=self.school,
            mode=Tenant.SCHOOL,
            name="Term 1",
            academic_year="2026-2027",
            starts_on=date(2026, 1, 1),
            ends_on=date(2026, 6, 1),
        )
        timetable_period_one = TimetablePeriod.objects.create(
            tenant=self.school,
            name="Period One",
            period_index=1,
            start_time=time(9, 0),
            end_time=time(10, 0),
        )
        timetable_period_two = TimetablePeriod.objects.create(
            tenant=self.school,
            name="Period Two",
            period_index=2,
            start_time=time(10, 0),
            end_time=time(11, 0),
        )
        assigned_timetable = SchoolTimetable.objects.create(
            tenant=self.school,
            class_section=section_one,
            subject=subject_one,
            teacher=teacher,
            school_period=timetable_period_one,
            day_of_week=1,
        )
        SchoolTimetable.objects.create(
            tenant=self.school,
            class_section=section_two,
            subject=subject_two,
            teacher=other_teacher,
            school_period=timetable_period_two,
            day_of_week=2,
        )
        assigned_pupil = Student.objects.create(
            tenant=self.school,
            student_id="ASSIGNED-1",
            full_name="Assigned Pupil",
            email="assigned-pupil@example.test",
            mode=Tenant.SCHOOL,
        )
        other_pupil = Student.objects.create(
            tenant=self.school,
            student_id="OTHER-1",
            full_name="Other Pupil",
            email="other-pupil@example.test",
            mode=Tenant.SCHOOL,
        )
        PupilClassPlacement.objects.create(
            tenant=self.school,
            pupil=assigned_pupil,
            class_section=section_one,
            academic_year="2026-2027",
        )
        PupilClassPlacement.objects.create(
            tenant=self.school,
            pupil=other_pupil,
            class_section=section_two,
            academic_year="2026-2027",
        )

        teacher_client = APIClient()
        teacher_client.force_authenticate(teacher_user)
        subjects = teacher_client.get("/api/schools/subjects/")
        sections = teacher_client.get("/api/schools/class-sections/")
        timetable = teacher_client.get("/api/schools/timetable/")
        placements = teacher_client.get("/api/schools/class-placements/")
        roster = teacher_client.get("/api/students/")
        self.assertEqual([row["id"] for row in subjects.data["results"]], [subject_one.pk])
        self.assertEqual([row["id"] for row in sections.data["results"]], [section_one.pk])
        self.assertEqual(
            [row["id"] for row in timetable.data["results"]],
            [assigned_timetable.pk],
        )
        self.assertEqual([row["id"] for row in placements.data["results"]], [
            PupilClassPlacement.objects.get(pupil=assigned_pupil).pk
        ])
        self.assertEqual([row["id"] for row in roster.data["results"]], [assigned_pupil.pk])
        self.assertNotIn("email", roster.data["results"][0])
        self.assertEqual(teacher_client.get("/api/attendance/").data["count"], 0)
        self.assertEqual(teacher_client.get("/api/grades/").data["count"], 0)
        self.assertEqual(teacher_client.get("/api/enrollments/").data["count"], 0)

        unauthorized_assessment = teacher_client.post(
            "/api/schools/assessments/",
            {
                "class_section": section_two.pk,
                "subject": subject_two.pk,
                "academic_period": period.pk,
                "title": "Restricted exam",
                "category": "exam",
                "max_score": "100",
                "weight_percent": "100",
            },
            format="json",
        )
        self.assertEqual(unauthorized_assessment.status_code, 403)

        assigned_assessment = teacher_client.post(
            "/api/schools/assessments/",
            {
                "class_section": section_one.pk,
                "subject": subject_one.pk,
                "academic_period": period.pk,
                "title": "Assigned exam",
                "category": "exam",
                "max_score": "50",
                "weight_percent": "100",
            },
            format="json",
        )
        self.assertEqual(assigned_assessment.status_code, 201)
        attendance = teacher_client.post(
            "/api/schools/attendance/",
            {
                "class_section": section_one.pk,
                "pupil": assigned_pupil.pk,
                "academic_period": period.pk,
                "date": "2026-03-01",
                "subject": subject_one.pk,
                "status": "present",
            },
            format="json",
        )
        self.assertEqual(attendance.status_code, 201)
        mark = teacher_client.post(
            "/api/schools/marks/",
            {
                "assessment": assigned_assessment.data["id"],
                "pupil": assigned_pupil.pk,
                "score": "40",
            },
            format="json",
        )
        self.assertEqual(mark.status_code, 201)
        self.assertEqual(
            teacher_client.delete(f"/api/schools/marks/{mark.data['id']}/").status_code,
            403,
        )
        over_max_mark = teacher_client.post(
            "/api/schools/marks/",
            {
                "assessment": assigned_assessment.data["id"],
                "pupil": assigned_pupil.pk,
                "score": "51",
            },
            format="json",
        )
        self.assertEqual(over_max_mark.status_code, 400)

    def test_class_teacher_can_edit_only_unpublished_homeroom_remarks(self):
        from schools.models import (
            ClassAssignment,
            ClassSection,
            GradeLevel,
            SchoolAssessment,
            SchoolMark,
            Subject,
            TermResult,
        )

        person = Person.objects.create(
            tenant=self.school, full_name="Homeroom Teacher", email="homeroom@example.test"
        )
        teacher_user = User.objects.create_user(
            username="homeroom-teacher",
            password="secret",
            tenant=self.school,
            person=person,
            role=User.TEACHER,
        )
        staff = Staff.objects.create(
            tenant=self.school,
            person=person,
            employee_id="T-HOME",
            job_title="Teacher",
        )
        grade = GradeLevel.objects.create(
            tenant=self.school, name="Grade 3", sequence_order=3
        )
        section = ClassSection.objects.create(
            tenant=self.school,
            grade_level=grade,
            academic_year="2026-2027",
            name="Green",
            homeroom_teacher=staff,
        )
        period = AcademicPeriod.objects.create(
            tenant=self.school,
            mode=Tenant.SCHOOL,
            name="Term 2",
            academic_year="2026-2027",
            starts_on=date(2026, 1, 1),
            ends_on=date(2026, 6, 1),
        )
        pupil = Student.objects.create(
            tenant=self.school,
            student_id="HOME-1",
            full_name="Homeroom Pupil",
            mode=Tenant.SCHOOL,
        )
        subject_staff = Staff.objects.create(
            tenant=self.school,
            person=Person.objects.create(
                tenant=self.school,
                full_name="Subject Colleague",
                email="subject-colleague@example.test",
            ),
            employee_id="T-COLLEAGUE",
            job_title="Teacher",
        )
        subject = Subject.objects.create(
            tenant=self.school, code="SCI-3", name="Science"
        )
        ClassAssignment.objects.create(
            tenant=self.school,
            class_section=section,
            subject=subject,
            teacher=subject_staff,
        )
        assessment = SchoolAssessment.objects.create(
            tenant=self.school,
            class_section=section,
            subject=subject,
            academic_period=period,
            title="Class science exam",
            category=SchoolAssessment.EXAM,
            max_score=Decimal("100"),
            weight_percent=Decimal("100"),
            created_by=subject_staff,
        )
        mark = SchoolMark.objects.create(
            tenant=self.school,
            assessment=assessment,
            pupil=pupil,
            score=Decimal("82"),
        )
        another_pupil = Student.objects.create(
            tenant=self.school,
            student_id="HOME-2",
            full_name="Another Homeroom Pupil",
            mode=Tenant.SCHOOL,
        )
        result = TermResult.objects.create(
            tenant=self.school,
            pupil=pupil,
            class_section=section,
            academic_period=period,
        )
        teacher_client = APIClient()
        teacher_client.force_authenticate(teacher_user)
        class_marks = teacher_client.get("/api/schools/marks/")
        self.assertEqual([row["id"] for row in class_marks.data["results"]], [mark.pk])
        self.assertEqual(
            teacher_client.post(
                "/api/schools/marks/",
                {"assessment": assessment.pk, "pupil": another_pupil.pk, "score": "90"},
                format="json",
            ).status_code,
            403,
        )
        remarks = teacher_client.patch(
            f"/api/schools/term-results/{result.pk}/",
            {"homeroom_remarks": "Participates well."},
            format="json",
        )
        self.assertEqual(remarks.status_code, 200)
        result.refresh_from_db()
        self.assertEqual(result.homeroom_remarks, "Participates well.")

        publish_attempt = teacher_client.patch(
            f"/api/schools/term-results/{result.pk}/",
            {"is_published": True},
            format="json",
        )
        self.assertEqual(publish_attempt.status_code, 403)
        calculate_attempt = teacher_client.post(
            f"/api/schools/term-results/{result.pk}/calculate/",
            {},
            format="json",
        )
        self.assertEqual(calculate_attempt.status_code, 403)

    def test_guardian_reads_only_linked_pupils_and_published_school_results(self):
        from schools.models import (
            ClassSection,
            GradeLevel,
            PupilClassPlacement,
            SchoolTimetable,
            Subject,
            TimetablePeriod,
            TermResult,
        )

        guardian = User.objects.create_user(
            username="school-guardian-scope",
            password="secret",
            tenant=self.school,
            role=User.GUARDIAN,
        )
        grade = GradeLevel.objects.create(
            tenant=self.school, name="Grade 6", sequence_order=6
        )
        linked_section = ClassSection.objects.create(
            tenant=self.school,
            grade_level=grade,
            academic_year="2026-2027",
            name="Blue",
        )
        other_section = ClassSection.objects.create(
            tenant=self.school,
            grade_level=grade,
            academic_year="2026-2027",
            name="Gold",
        )
        linked_pupil = Student.objects.create(
            tenant=self.school,
            student_id="GUARDIAN-1",
            full_name="Linked Pupil",
            mode=Tenant.SCHOOL,
            guardian=guardian,
        )
        other_pupil = Student.objects.create(
            tenant=self.school,
            student_id="GUARDIAN-2",
            full_name="Unlinked Pupil",
            mode=Tenant.SCHOOL,
        )
        PupilClassPlacement.objects.create(
            tenant=self.school,
            pupil=linked_pupil,
            class_section=linked_section,
            academic_year="2026-2027",
        )
        PupilClassPlacement.objects.create(
            tenant=self.school,
            pupil=other_pupil,
            class_section=other_section,
            academic_year="2026-2027",
        )
        subject = Subject.objects.create(
            tenant=self.school, code="HIST-6", name="History"
        )
        from schools.models import ClassAssignment

        ClassAssignment.objects.create(
            tenant=self.school,
            class_section=linked_section,
            subject=subject,
            teacher=Staff.objects.create(
                tenant=self.school,
                person=Person.objects.create(
                    tenant=self.school,
                    full_name="History Teacher",
                    email="history@example.test",
                ),
                employee_id="T-HIST",
                job_title="Teacher",
            ),
        )
        timetable_period = TimetablePeriod.objects.create(
            tenant=self.school,
            name="Morning",
            period_index=1,
            start_time=time(8, 0),
            end_time=time(9, 0),
        )
        linked_timetable = SchoolTimetable.objects.create(
            tenant=self.school,
            class_section=linked_section,
            subject=subject,
            teacher=Staff.objects.get(employee_id="T-HIST"),
            school_period=timetable_period,
            day_of_week=1,
        )
        SchoolTimetable.objects.create(
            tenant=self.school,
            class_section=other_section,
            subject=subject,
            teacher=Staff.objects.get(employee_id="T-HIST"),
            school_period=timetable_period,
            day_of_week=2,
        )
        period = AcademicPeriod.objects.create(
            tenant=self.school,
            mode=Tenant.SCHOOL,
            name="Guardian Term",
            academic_year="2026-2027",
            starts_on=date(2026, 1, 1),
            ends_on=date(2026, 6, 1),
        )
        published = TermResult.objects.create(
            tenant=self.school,
            pupil=linked_pupil,
            class_section=linked_section,
            academic_period=period,
            is_published=True,
        )
        TermResult.objects.create(
            tenant=self.school,
            pupil=linked_pupil,
            class_section=linked_section,
            academic_period=AcademicPeriod.objects.create(
                tenant=self.school,
                mode=Tenant.SCHOOL,
                name="Guardian Term 2",
                academic_year="2026-2027",
                starts_on=date(2026, 6, 2),
                ends_on=date(2026, 12, 31),
            ),
            is_published=False,
        )
        guardian_client = APIClient()
        guardian_client.force_authenticate(guardian)

        placements = guardian_client.get("/api/schools/class-placements/")
        timetable = guardian_client.get("/api/schools/timetable/")
        results = guardian_client.get("/api/schools/term-results/")
        pupils = guardian_client.get("/api/students/")
        self.assertEqual(len(placements.data["results"]), 1)
        self.assertEqual([row["id"] for row in timetable.data["results"]], [linked_timetable.pk])
        self.assertEqual([row["id"] for row in results.data["results"]], [published.pk])
        self.assertEqual([row["id"] for row in pupils.data["results"]], [linked_pupil.pk])

    def test_finance_workspace_limits_student_directory_and_non_finance_records(self):
        finance = User.objects.create_user(
            username="school-finance-scope",
            password="secret",
            tenant=self.school,
            role=User.FINANCE_OFFICER,
        )
        Student.objects.create(
            tenant=self.school,
            student_id="FIN-1",
            full_name="Fee Pupil",
            email="private@example.test",
            mode=Tenant.SCHOOL,
        )
        finance_client = APIClient()
        finance_client.force_authenticate(finance)

        pupils = finance_client.get("/api/students/")
        self.assertEqual(pupils.status_code, 200)
        self.assertNotIn("email", pupils.data["results"][0])
        self.assertEqual(finance_client.get("/api/fee-plans/").status_code, 200)
        self.assertEqual(finance_client.get("/api/staff/").status_code, 403)
        self.assertEqual(finance_client.get("/api/guardians/").status_code, 403)
        self.assertEqual(finance_client.get("/api/enrollments/").status_code, 403)
        self.assertEqual(finance_client.get("/api/schools/attendance/").status_code, 403)
        self.assertEqual(finance_client.get("/api/attendance/").data["count"], 0)

    def test_tenant_record_delete_requires_a_write_role(self):
        period = AcademicPeriod.objects.create(
            tenant=self.school,
            mode=Tenant.SCHOOL,
            name="Term to remove",
            starts_on=date(2026, 1, 1),
            ends_on=date(2026, 4, 1),
        )
        teacher = User.objects.create_user(
            username="read-only-teacher",
            password="secret",
            tenant=self.school,
            role=User.CLASS_TEACHER,
        )
        teacher_client = APIClient()
        teacher_client.force_authenticate(teacher)
        denied = teacher_client.delete(f"/api/periods/{period.pk}/")
        self.assertEqual(denied.status_code, 403)
        allowed = self.client.delete(f"/api/periods/{period.pk}/")
        self.assertEqual(allowed.status_code, 204)

    def test_domain_record_cannot_be_deleted_while_referenced(self):
        from schools.models import ClassSection, GradeLevel

        grade = GradeLevel.objects.create(
            tenant=self.school,
            name="Grade with section",
            sequence_order=4,
        )
        ClassSection.objects.create(
            tenant=self.school,
            grade_level=grade,
            academic_year="2026-2027",
            name="Blue",
        )
        response = self.client.delete(f"/api/schools/grade-levels/{grade.pk}/")
        self.assertEqual(response.status_code, 400)
        self.assertTrue(GradeLevel.objects.filter(pk=grade.pk).exists())

    def test_guardian_can_submit_and_track_only_own_admission(self):
        guardian_person = Person.objects.create(
            tenant=self.school,
            full_name="Parent Example",
            email="parent@example.test",
        )
        guardian = User.objects.create_user(
            username="parent-example",
            password="secret",
            tenant=self.school,
            person=guardian_person,
            role=User.GUARDIAN,
            email=guardian_person.email,
        )
        another_guardian = User.objects.create_user(
            username="another-parent",
            password="secret",
            tenant=self.school,
            role=User.GUARDIAN,
        )
        private_application = Application.objects.create(
            tenant=self.school,
            applicant_name="Private Applicant",
            email="private-applicant@example.test",
            mode=Tenant.SCHOOL,
            submitted_by=another_guardian,
        )
        client = APIClient()
        client.force_authenticate(guardian)
        submitted = client.post(
            "/api/admissions/",
            {
                "applicant_name": "Applicant Example",
                "email": "applicant@example.test",
                "requested_level": "Grade 4",
            },
            format="json",
        )
        self.assertEqual(submitted.status_code, 201)
        self.assertEqual(submitted.data["submitted_by"], guardian.pk)
        tracked = client.get("/api/admissions/")
        self.assertEqual(tracked.data["count"], 1)
        self.assertEqual(tracked.data["results"][0]["id"], submitted.data["id"])
        self.assertNotEqual(tracked.data["results"][0]["id"], private_application.pk)
        decision = client.post(
            f"/api/admissions/{submitted.data['id']}/decide/",
            {"status": "approved"},
            format="json",
        )
        self.assertEqual(decision.status_code, 403)
        self.assertEqual(
            client.delete(f"/api/admissions/{submitted.data['id']}/").status_code,
            405,
        )

    def test_payment_accepts_partial_amount_and_rejects_overpayment(self):
        student = Student.objects.create(
            tenant=self.school, student_id="P2", full_name="Pupil", mode=Tenant.SCHOOL
        )
        invoice = Invoice.objects.create(
            tenant=self.school,
            student=student,
            description="Term fees",
            amount=Decimal("100.00"),
        )
        partial = self.client.post(
            "/api/payments/",
            {"invoice": invoice.pk, "amount": "35.00", "reference": "RCPT-1"},
        )
        self.assertEqual(partial.status_code, 201)
        self.assertEqual(partial.data["amount"], "35.00")
        overpayment = self.client.post(
            "/api/payments/",
            {"invoice": invoice.pk, "amount": "65.01", "reference": "RCPT-2"},
        )
        self.assertEqual(overpayment.status_code, 400)
        self.assertEqual(Payment.objects.filter(invoice=invoice).count(), 1)

    def test_administrator_cannot_view_another_tenant_application(self):
        application = Application.objects.create(
            tenant=self.other,
            applicant_name="Private applicant",
            email="private@example.test",
            mode=Tenant.SCHOOL,
        )
        response = self.client.get(f"/api/admissions/{application.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_platform_admin_cannot_read_private_student_records(self):
        platform = User.objects.create_user(
            username="platform-reader", password="secret", role=User.PLATFORM_ADMIN
        )
        client = APIClient()
        client.force_authenticate(platform)
        response = client.get("/api/students/")
        self.assertEqual(response.status_code, 403)
        tenant_response = client.get("/api/tenants/")
        self.assertEqual(tenant_response.data["count"], 2)

    def test_openapi_schema_is_accessible(self):
        response = APIClient().get("/api/schema/")
        self.assertEqual(response.status_code, 200)

    def test_current_user_endpoint_returns_role_and_tenant(self):
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["role"], User.INSTITUTION_ADMIN)
        self.assertEqual(response.data["tenant"], self.school.pk)

    def test_principal_can_create_tenant_bound_staff_account_once(self):
        from .models import Staff

        principal = User.objects.create_user(
            username="principal-a",
            password="secret",
            tenant=self.school,
            role=User.PRINCIPAL,
        )
        client = APIClient()
        client.force_authenticate(principal)
        response = client.post(
            "/api/accounts/",
            {
                "username": "teacher-a",
                "email": "teacher-a@example.test",
                "first_name": "Amina",
                "last_name": "Teacher",
                "role": User.TEACHER,
                "employee_id": "T-A1",
                "job_title": "Teacher",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        account = User.objects.get(username="teacher-a")
        self.assertEqual(account.tenant, self.school)
        self.assertEqual(account.person.staff_profile.employee_id, "T-A1")
        self.assertTrue(account.check_password(response.data["temporary_password"]))
        self.assertNotIn("temporary_password", client.get("/api/accounts/").data[0])
        staff_rows = client.get("/api/staff/").data["results"]
        self.assertIn("Amina Teacher", [row["person_name"] for row in staff_rows])
        updated = client.patch(
            f"/api/accounts/{account.pk}/",
            {
                "first_name": "Amina Updated",
                "email": "amina.updated@example.test",
                "phone": "+252612345678",
                "password": "Secure-91!Tree-River#Clock",
            },
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        account.refresh_from_db()
        self.assertEqual(account.person.full_name, "Amina Updated Teacher")
        self.assertEqual(account.person.email, "amina.updated@example.test")
        self.assertEqual(account.person.phone, "+252612345678")
        self.assertTrue(account.check_password("Secure-91!Tree-River#Clock"))
        self.assertNotIn("password", updated.data)
        removed = client.delete(f"/api/accounts/{account.pk}/")
        self.assertEqual(removed.status_code, 204)
        self.assertFalse(User.objects.filter(pk=account.pk).exists())

    def test_institution_admin_can_appoint_principal(self):
        response = self.client.post(
            "/api/accounts/",
            {
                "username": "appointed-principal",
                "email": "appointed-principal@example.test",
                "first_name": "School",
                "last_name": "Principal",
                "role": User.PRINCIPAL,
                "password": "Secure-91!Tree-River#Clock",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        principal = User.objects.get(username="appointed-principal")
        self.assertEqual(principal.role, User.PRINCIPAL)
        self.assertEqual(principal.person.staff_profile.tenant, self.school)
        self.assertTrue(principal.check_password("Secure-91!Tree-River#Clock"))
        self.assertNotIn("temporary_password", response.data)

    def test_principal_cannot_create_another_principal_or_admin_account(self):
        principal = User.objects.create_user(
            username="principal-b",
            password="secret",
            tenant=self.school,
            role=User.PRINCIPAL,
        )
        client = APIClient()
        client.force_authenticate(principal)
        for username, role in (
            ("principal-c", User.PRINCIPAL),
            ("admin-b", User.INSTITUTION_ADMIN),
        ):
            response = client.post(
                "/api/accounts/",
                {
                    "username": username,
                    "email": f"{username}@example.test",
                    "first_name": "School",
                    "last_name": "User",
                    "role": role,
                },
                format="json",
            )
            self.assertEqual(response.status_code, 400)
            self.assertFalse(User.objects.filter(username=username).exists())

    def test_guardian_account_is_linked_only_to_same_tenant_pupil(self):
        pupil = Student.objects.create(
            tenant=self.school,
            student_id="P-LINK",
            full_name="Linked Pupil",
            mode=Tenant.SCHOOL,
        )
        client = APIClient()
        client.force_authenticate(self.admin)
        response = client.post(
            "/api/accounts/",
            {
                "username": "linked-guardian",
                "email": "linked-guardian@example.test",
                "first_name": "Linked",
                "last_name": "Guardian",
                "role": User.GUARDIAN,
                "linked_student_id": pupil.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        guardian = User.objects.get(username="linked-guardian")
        self.assertTrue(
            pupil.guardian_links.filter(guardian__person__user=guardian).exists()
        )
        listed_accounts = self.client.get("/api/accounts/").data
        self.assertIn(guardian.pk, {account["id"] for account in listed_accounts})
        updated_guardian = self.client.patch(
            f"/api/accounts/{guardian.pk}/",
            {
                "password": "Secure-91!Tree-River#Clock",
                "phone": "+252612345678",
            },
            format="json",
        )
        self.assertEqual(updated_guardian.status_code, 200)
        guardian.refresh_from_db()
        self.assertTrue(guardian.check_password("Secure-91!Tree-River#Clock"))
        self.assertEqual(guardian.person.phone, "+252612345678")
        self.assertEqual(
            self.client.delete(f"/api/accounts/{guardian.pk}/").status_code,
            403,
        )

        other_client = APIClient()
        other_guardian = User.objects.create_user(
            username="other-school-admin",
            password="secret",
            tenant=self.other,
            role=User.INSTITUTION_ADMIN,
        )
        other_client.force_authenticate(other_guardian)
        rejected = other_client.post(
            "/api/accounts/",
            {
                "username": "bad-link",
                "email": "bad-link@example.test",
                "first_name": "Bad",
                "last_name": "Link",
                "role": User.GUARDIAN,
                "linked_student_id": pupil.pk,
            },
            format="json",
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertFalse(User.objects.filter(username="bad-link").exists())

    def test_pupil_account_attaches_to_existing_admission_record(self):
        application = Application.objects.create(
            tenant=self.school,
            applicant_name="Admitted Pupil",
            email="admitted@example.test",
            mode=Tenant.SCHOOL,
            requested_level="Grade 4",
        )
        decision = self.client.post(
            f"/api/admissions/{application.pk}/decide/",
            {"status": "approved"},
            format="json",
        )
        self.assertEqual(decision.status_code, 200)
        student = Student.objects.get(email="admitted@example.test")

        response = self.client.post(
            "/api/accounts/",
            {
                "username": "admitted-pupil",
                "email": "pupil-login@example.test",
                "first_name": "Admitted",
                "last_name": "Pupil",
                "role": User.PUPIL,
                "existing_student_id": student.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        student.refresh_from_db()
        self.assertEqual(student.user.username, "admitted-pupil")
        self.assertEqual(Student.objects.filter(tenant=self.school).count(), 1)
        listed_accounts = self.client.get("/api/accounts/").data
        self.assertIn(student.user_id, {account["id"] for account in listed_accounts})

    def test_registration_enforces_prerequisite_and_timetable_conflicts(self):
        university = Tenant.objects.create(
            name="University B", slug="university-b", mode=Tenant.UNIVERSITY
        )
        registrar = User.objects.create_user(
            username="registrar-b",
            password="secret",
            tenant=university,
            role=User.INSTITUTION_ADMIN,
        )
        learner = Student.objects.create(
            tenant=university,
            student_id="U2",
            full_name="Learner",
            mode=Tenant.UNIVERSITY,
        )
        period = AcademicPeriod.objects.create(
            tenant=university,
            mode=Tenant.UNIVERSITY,
            name="Semester 1",
            starts_on=date(2026, 1, 1),
            ends_on=date(2026, 6, 1),
        )
        prerequisite = Course.objects.create(
            tenant=university, code="CS100", title="Foundations", mode=Tenant.UNIVERSITY
        )
        advanced = Course.objects.create(
            tenant=university,
            code="CS200",
            title="Advanced Computing",
            mode=Tenant.UNIVERSITY,
            day_of_week=1,
            starts_at=time(9, 0),
            ends_at=time(10, 0),
        )
        advanced.prerequisites.add(prerequisite)
        client = APIClient()
        client.force_authenticate(registrar)
        url = "/api/registrations/"
        payload = {"student": learner.pk, "course": advanced.pk, "period": period.pk}
        blocked = client.post(url, payload)
        self.assertEqual(blocked.status_code, 400)

        learner.grades.create(
            tenant=university,
            course=prerequisite,
            period=period,
            title="Final",
            score=Decimal("80"),
            approved=True,
        )
        registered = client.post(url, payload)
        self.assertEqual(registered.status_code, 201)
        conflict = Course.objects.create(
            tenant=university,
            code="CS201",
            title="Conflicting Seminar",
            mode=Tenant.UNIVERSITY,
            day_of_week=1,
            starts_at=time(9, 30),
            ends_at=time(10, 30),
        )
        conflict_response = client.post(
            url,
            {"student": learner.pk, "course": conflict.pk, "period": period.pk},
        )
        self.assertEqual(conflict_response.status_code, 400)

    def test_school_promotion_requires_approved_results(self):
        pupil = Student.objects.create(
            tenant=self.school, student_id="P3", full_name="Pupil", mode=Tenant.SCHOOL
        )
        response = self.client.post(f"/api/students/{pupil.pk}/promote/", {"level": "Grade 5"})
        self.assertEqual(response.status_code, 400)
        pupil.refresh_from_db()
        self.assertEqual(pupil.level, "")

    def test_transcript_weights_assessments_and_course_credits(self):
        university = Tenant.objects.create(
            name="University A", slug="university-a", mode=Tenant.UNIVERSITY
        )
        admin = User.objects.create_user(
            username="university-admin",
            password="secret",
            tenant=university,
            role=User.INSTITUTION_ADMIN,
        )
        student = Student.objects.create(
            tenant=university,
            student_id="U1",
            full_name="University Student",
            mode=Tenant.UNIVERSITY,
        )
        period = AcademicPeriod.objects.create(
            tenant=university,
            mode=Tenant.UNIVERSITY,
            name="Semester 1",
            starts_on=date(2026, 1, 1),
            ends_on=date(2026, 6, 1),
        )
        course = Course.objects.create(
            tenant=university,
            code="CS101",
            title="Computing",
            mode=Tenant.UNIVERSITY,
            credits=3,
        )
        for title, score, weight in (("Midterm", 80, 40), ("Final", 90, 60)):
            grade = student.grades.create(
                tenant=university,
                course=course,
                period=period,
                title=title,
                score=Decimal(score),
                weight=Decimal(weight),
            )
            self.client.force_authenticate(admin)
            approval = self.client.post(f"/api/grades/{grade.pk}/approve/")
            self.assertEqual(approval.status_code, 200)

        transcript = self.client.get(f"/api/students/{student.pk}/transcript/")
        self.assertEqual(transcript.status_code, 200)
        self.assertEqual(transcript.data["entries"][0]["score"], "86.00")
        self.assertEqual(transcript.data["credits_completed"], 3)
        self.assertEqual(transcript.data["cgpa"], 3.44)

    def test_demo_seed_is_repeatable_and_creates_distinct_university_student_role(self):
        call_command("seed_demo", verbosity=0)
        student = User.objects.get(username="universitystudent")
        self.assertEqual(student.role, User.UNI_STUDENT)
        self.assertTrue(student.check_password("DemoPass123!"))
        self.assertTrue(student.has_role(User.UNI_STUDENT))

        student.set_password("changed-locally")
        student.save(update_fields=["password"])
        call_command("seed_demo", verbosity=0)

        student.refresh_from_db()
        self.assertTrue(student.check_password("DemoPass123!"))
        self.assertEqual(Student.objects.filter(tenant__slug="demo-school").count(), 1)

    def test_university_grade_submission_calculates_grade_and_prevents_status_bypass(self):
        from django.utils import timezone

        from universities.models import (
            Course,
            CourseOffering,
            CourseRegistration,
            Department,
            Faculty,
            Semester,
            UniversityAssessment,
            UniversityGrade,
        )

        university = Tenant.objects.create(
            name="University Grades", slug="university-grades", mode=Tenant.UNIVERSITY
        )
        admin = User.objects.create_user(
            username="grade-admin",
            password="secret",
            tenant=university,
            role=User.INSTITUTION_ADMIN,
        )
        student = Student.objects.create(
            tenant=university,
            student_id="UG1",
            full_name="Grade Student",
            mode=Tenant.UNIVERSITY,
        )
        period = AcademicPeriod.objects.create(
            tenant=university,
            mode=Tenant.UNIVERSITY,
            name="Semester",
            starts_on=date(2026, 1, 1),
            ends_on=date(2026, 12, 31),
        )
        semester = Semester.objects.create(
            tenant=university,
            academic_period=period,
            registration_open=timezone.now(),
            add_drop_deadline=timezone.now(),
        )
        faculty = Faculty.objects.create(tenant=university, code="SCI", name="Science")
        department = Department.objects.create(
            tenant=university, faculty=faculty, code="CS", name="Computing"
        )
        course = Course.objects.create(
            tenant=university, department=department, code="CS1", title="Computing", credit_hours=3
        )
        offering = CourseOffering.objects.create(
            tenant=university,
            semester=semester,
            course=course,
            section_code="A",
            capacity=20,
        )
        registration = CourseRegistration.objects.create(
            tenant=university,
            student=student,
            course_offering=offering,
            semester=semester,
            status=CourseRegistration.REGISTERED,
        )
        assessment = UniversityAssessment.objects.create(
            tenant=university,
            course_offering=offering,
            title="Final Exam",
            max_score=Decimal("50"),
            weight_percent=Decimal("100"),
        )
        client = APIClient()
        client.force_authenticate(admin)

        response = client.post(
            "/api/universities/grades/",
            {
                "registration": registration.pk,
                "assessment_scores_json": {str(assessment.pk): "40"},
                "status": UniversityGrade.APPROVED,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], UniversityGrade.DRAFT)

        submitted = client.post(f"/api/universities/grades/{response.data['id']}/submit/")
        self.assertEqual(submitted.status_code, 200)
        self.assertEqual(submitted.data["status"], UniversityGrade.SUBMITTED)
        self.assertEqual(submitted.data["total_score"], "80.00")
        self.assertEqual(submitted.data["letter_grade"], "A")
        self.assertEqual(submitted.data["grade_point"], "4.00")

    def test_university_student_can_drop_own_registration_before_deadline_only(self):
        from django.utils import timezone

        from universities.models import CourseOffering, CourseRegistration, Department, Faculty, Semester

        university = Tenant.objects.create(
            name="University Registration", slug="university-registration", mode=Tenant.UNIVERSITY
        )
        student_user = User.objects.create_user(
            username="registration-student",
            password="secret",
            tenant=university,
            role=User.UNI_STUDENT,
        )
        student = Student.objects.create(
            tenant=university,
            user=student_user,
            student_id="UR1",
            full_name="Registration Student",
            mode=Tenant.UNIVERSITY,
        )
        other_student = Student.objects.create(
            tenant=university,
            student_id="UR2",
            full_name="Other Student",
            mode=Tenant.UNIVERSITY,
        )
        period = AcademicPeriod.objects.create(
            tenant=university,
            mode=Tenant.UNIVERSITY,
            name="Registration Semester",
            starts_on=date(2026, 1, 1),
            ends_on=date(2026, 12, 31),
        )
        semester = Semester.objects.create(
            tenant=university,
            academic_period=period,
            registration_open=timezone.now() - timezone.timedelta(days=1),
            add_drop_deadline=timezone.now() + timezone.timedelta(days=1),
        )
        faculty = Faculty.objects.create(tenant=university, code="ENG", name="Engineering")
        department = Department.objects.create(
            tenant=university, faculty=faculty, code="CS", name="Computing"
        )
        from universities.models import Course

        course = Course.objects.create(
            tenant=university,
            department=department,
            code="CS101",
            title="Computing",
            credit_hours=3,
        )
        offering = CourseOffering.objects.create(
            tenant=university,
            semester=semester,
            course=course,
            section_code="A",
            capacity=20,
        )
        own_registration = CourseRegistration.objects.create(
            tenant=university,
            student=student,
            course_offering=offering,
            semester=semester,
        )
        other_registration = CourseRegistration.objects.create(
            tenant=university,
            student=other_student,
            course_offering=CourseOffering.objects.create(
                tenant=university,
                semester=semester,
                course=course,
                section_code="B",
                capacity=20,
            ),
            semester=semester,
        )
        client = APIClient()
        client.force_authenticate(student_user)

        dropped = client.post(
            f"/api/universities/registrations/{own_registration.pk}/drop/"
        )
        self.assertEqual(dropped.status_code, 200)
        self.assertEqual(dropped.data["status"], CourseRegistration.DROPPED)
        hidden_other_registration = client.post(
            f"/api/universities/registrations/{other_registration.pk}/drop/"
        )
        self.assertEqual(hidden_other_registration.status_code, 404)

        semester.add_drop_deadline = timezone.now() - timezone.timedelta(seconds=1)
        semester.save(update_fields=["add_drop_deadline"])
        late_registration = CourseRegistration.objects.create(
            tenant=university,
            student=student,
            course_offering=CourseOffering.objects.create(
                tenant=university,
                semester=semester,
                course=course,
                section_code="C",
                capacity=20,
            ),
            semester=semester,
        )
        late_drop = client.post(
            f"/api/universities/registrations/{late_registration.pk}/drop/"
        )
        self.assertEqual(late_drop.status_code, 400)
        late_registration.refresh_from_db()
        self.assertEqual(late_registration.status, CourseRegistration.PENDING_ADVISER)

    def test_platform_provisions_institution_plan_domain_and_tenant_admin(self):
        platform = User.objects.create_user(
            username="platform-provisioner",
            password="secret",
            role=User.PLATFORM_ADMIN,
        )
        client = APIClient()
        client.force_authenticate(platform)
        plan_response = client.post(
            "/api/plans/",
            {
                "code": "standard",
                "name": "Standard",
                "monthly_price": "49.00",
                "max_students": 500,
                "max_staff": 50,
                "features": ["attendance", "reports"],
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(plan_response.status_code, 201)
        plan = Plan.objects.get(code="standard")

        response = client.post(
            "/api/tenants/",
            {
                "name": "Provisioned School",
                "slug": "provisioned-school",
                "mode": Tenant.SCHOOL,
                "contact_email": "office@provisioned.test",
                "primary_color": "#123456",
                "plan": plan.pk,
                "domain": "school.provisioned.test",
                "administrator_username": "registrar",
                "administrator_email": "registrar@provisioned.test",
                "administrator_first_name": "Talia",
                "administrator_last_name": "Registrar",
                "administrator_password": "Strong-Custom-Password-42!",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["contact_email"], "office@provisioned.test")
        self.assertEqual(response.data["domains"], ["school.provisioned.test"])
        tenant = Tenant.objects.get(slug="provisioned-school")
        self.assertEqual(TenantDomain.objects.get(tenant=tenant).domain, "school.provisioned.test")
        admin = User.objects.get(username="registrar")
        self.assertEqual(admin.tenant, tenant)
        self.assertEqual(admin.role, User.INSTITUTION_ADMIN)
        self.assertTrue(admin.check_password(response.data["tenant_administrator"]["temporary_password"]))
        self.assertEqual(
            response.data["tenant_administrator"]["temporary_password"],
            "Strong-Custom-Password-42!",
        )

    def test_platform_can_upload_tenant_logo_from_a_file(self):
        platform = User.objects.create_user(
            username="platform-logo-uploader",
            password="secret",
            role=User.PLATFORM_ADMIN,
        )
        client = APIClient()
        client.force_authenticate(platform)
        png = SimpleUploadedFile(
            "school-logo.png",
            b"\x89PNG\r\n\x1a\n" + b"\x00" * 4,
            content_type="image/png",
        )
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = client.post(
                "/api/tenants/",
                {
                    "name": "Logo School",
                    "slug": "logo-school",
                    "mode": Tenant.SCHOOL,
                    "contact_email": "office@logo-school.test",
                    "administrator_username": "logo-registrar",
                    "administrator_email": "registrar@logo-school.test",
                    "administrator_first_name": "Logo",
                    "administrator_last_name": "Registrar",
                    "logo_image": png,
                },
                format="multipart",
            )
            self.assertEqual(response.status_code, 201)
            self.assertIn("/media/tenant-logos/school-logo", response.data["logo_url"])

    def test_school_class_placement_enforces_capacity_and_scopes_teacher_roster(self):
        from schools.models import ClassSection, GradeLevel, PupilClassPlacement

        teacher_person = Person.objects.create(
            tenant=self.school,
            full_name="Class Teacher",
            email="class.teacher@example.test",
        )
        teacher_user = User.objects.create_user(
            username="class-teacher",
            password="secret",
            role=User.CLASS_TEACHER,
            tenant=self.school,
            person=teacher_person,
        )
        teacher = Staff.objects.create(
            tenant=self.school,
            person=teacher_person,
            employee_id="T-100",
            job_title="Class Teacher",
        )
        grade = GradeLevel.objects.create(tenant=self.school, name="Grade 5", sequence_order=5)
        section = ClassSection.objects.create(
            tenant=self.school,
            grade_level=grade,
            academic_year="2026",
            name="Blue",
            homeroom_teacher=teacher,
            capacity=1,
        )
        pupil = Student.objects.create(
            tenant=self.school,
            student_id="P-100",
            full_name="Placed Pupil",
            mode=Tenant.SCHOOL,
        )
        second_pupil = Student.objects.create(
            tenant=self.school,
            student_id="P-101",
            full_name="Second Pupil",
            mode=Tenant.SCHOOL,
        )
        placement_client = APIClient()
        placement_client.force_authenticate(self.admin)
        response = placement_client.post(
            "/api/schools/class-placements/",
            {
                "pupil": pupil.pk,
                "class_section": section.pk,
                "academic_year": "2026",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(PupilClassPlacement.objects.count(), 1)

        full_section_response = placement_client.post(
            "/api/schools/class-placements/",
            {
                "pupil": second_pupil.pk,
                "class_section": section.pk,
                "academic_year": "2026",
            },
            format="json",
        )
        self.assertEqual(full_section_response.status_code, 400)

        teacher_client = APIClient()
        teacher_client.force_authenticate(teacher_user)
        roster = teacher_client.get("/api/students/")
        self.assertEqual(roster.status_code, 200)
        self.assertEqual([row["id"] for row in roster.data["results"]], [pupil.pk])
