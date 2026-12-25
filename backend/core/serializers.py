import re
import secrets

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import FileExtensionValidator
from django.db import transaction
from rest_framework import serializers

from .models import (
    AcademicPeriod,
    Application,
    Attendance,
    AuditEvent,
    Course,
    FeePlan,
    Grade,
    Guardian,
    GuardianLink,
    Invoice,
    Payment,
    Person,
    Plan,
    Registration,
    Staff,
    Student,
    Tenant,
    TenantDomain,
    User,
)


def validate_logo_upload(value):
    return validate_image_upload(value, "Logo image")


def validate_profile_picture_upload(value):
    return validate_image_upload(value, "Profile picture")


def validate_image_upload(value, label):
    if value.size > 5 * 1024 * 1024:
        raise serializers.ValidationError(f"{label} must be 5 MB or smaller.")
    image_header = value.read(12)
    value.seek(0)
    valid_png = image_header.startswith(b"\x89PNG\r\n\x1a\n")
    valid_jpeg = image_header.startswith(b"\xff\xd8\xff")
    valid_webp = image_header[:4] == b"RIFF" and image_header[8:12] == b"WEBP"
    if not (valid_png or valid_jpeg or valid_webp):
        raise serializers.ValidationError(f"Upload a PNG, JPEG, or WebP {label.lower()}.")
    return value


def validate_transfer_letter_upload(value):
    if value.size > 15 * 1024 * 1024:
        raise serializers.ValidationError("Transfer letter must be 15 MB or smaller.")
    return value


def validate_admission_document(value):
    if value.size > 15 * 1024 * 1024:
        raise serializers.ValidationError("Document must be 15 MB or smaller.")
    header = value.read(12)
    value.seek(0)
    if not (header.startswith(b"%PDF-") or header.startswith(b"\x89PNG\r\n\x1a\n")
            or header.startswith(b"\xff\xd8\xff")):
        raise serializers.ValidationError("Upload a PDF, PNG, or JPEG document.")
    return value


class TenantSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source="plan.name", read_only=True, default="")
    domains = serializers.StringRelatedField(many=True, read_only=True)
    logo_url = serializers.SerializerMethodField()
    logo_image = serializers.FileField(required=False, write_only=True, allow_empty_file=False)

    class Meta:
        model = Tenant
        fields = "__all__"
        read_only_fields = ["created_at"]

    def get_logo_url(self, tenant):
        if not tenant.logo_image:
            return tenant.logo_url
        url = tenant.logo_image.url
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url

    def validate_logo_image(self, value):
        return validate_logo_upload(value)


class TenantProvisionSerializer(serializers.ModelSerializer):
    domain = serializers.CharField(required=False, allow_blank=True, write_only=True)
    logo_image = serializers.FileField(required=False, write_only=True, allow_empty_file=False)
    administrator_username = serializers.CharField(write_only=True, max_length=150)
    administrator_email = serializers.EmailField(write_only=True)
    administrator_first_name = serializers.CharField(write_only=True, max_length=150)
    administrator_last_name = serializers.CharField(write_only=True, max_length=150)
    administrator_password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, min_length=12, max_length=128
    )
    plan = serializers.PrimaryKeyRelatedField(
        queryset=Plan.objects.filter(is_active=True), required=False, allow_null=True
    )

    class Meta:
        model = Tenant
        fields = [
            "id",
            "name",
            "slug",
            "mode",
            "logo_url",
            "logo_image",
            "primary_color",
            "contact_email",
            "contact_phone",
            "address",
            "grading_scale_json",
            "settings",
            "is_active",
            "plan",
            "domain",
            "administrator_username",
            "administrator_email",
            "administrator_first_name",
            "administrator_last_name",
            "administrator_password",
        ]
        read_only_fields = ["id"]

    def validate_domain(self, value):
        domain = value.strip().lower()
        if not domain:
            return ""
        if "://" in domain or "/" in domain or ":" in domain:
            raise serializers.ValidationError("Enter a hostname only, without scheme or path.")
        labels = domain.rstrip(".").split(".")
        if any(
            not label
            or len(label) > 63
            or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
            for label in labels
        ):
            raise serializers.ValidationError("Enter a valid domain name.")
        return domain.rstrip(".")

    def validate_administrator_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is already in use.")
        return value

    def validate_logo_image(self, value):
        return validate_logo_upload(value)

    def validate_administrator_password(self, value):
        if not value:
            return value
        user = User(
            username=self.initial_data.get("administrator_username", ""),
            email=self.initial_data.get("administrator_email", ""),
            first_name=self.initial_data.get("administrator_first_name", ""),
            last_name=self.initial_data.get("administrator_last_name", ""),
        )
        try:
            validate_password(value, user=user)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return value

    def validate(self, attrs):
        email = attrs.get("administrator_email")
        if email and User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                {"administrator_email": "An account with this email already exists."}
            )
        domain = attrs.get("domain")
        if domain and TenantDomain.objects.filter(domain__iexact=domain).exists():
            raise serializers.ValidationError({"domain": "This domain is already assigned."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        domain = validated_data.pop("domain", "")
        username = validated_data.pop("administrator_username")
        email = validated_data.pop("administrator_email")
        first_name = validated_data.pop("administrator_first_name")
        last_name = validated_data.pop("administrator_last_name")
        initial_password = validated_data.pop("administrator_password", "") or secrets.token_urlsafe(18)
        tenant = Tenant.objects.create(**validated_data)

        if domain:
            TenantDomain.objects.create(tenant=tenant, domain=domain, is_primary=True)

        person = Person.objects.create(
            tenant=tenant,
            full_name=f"{first_name} {last_name}".strip(),
            email=email,
        )
        User.objects.create_user(
            username=username,
            password=initial_password,
            email=email,
            first_name=first_name,
            last_name=last_name,
            role=User.INSTITUTION_ADMIN,
            tenant=tenant,
            person=person,
        )
        self.context["initial_administrator_credentials"] = {
            "username": username,
            "email": email,
            "temporary_password": initial_password,
        }
        return tenant


class PlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Plan
        fields = "__all__"
        read_only_fields = ["created_at"]


class TenantDomainSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenantDomain
        fields = "__all__"
        read_only_fields = ["created_at"]

    def validate_domain(self, value):
        domain = value.strip().lower().rstrip(".")
        if "://" in domain or "/" in domain or ":" in domain:
            raise serializers.ValidationError("Enter a hostname only, without scheme or path.")
        labels = domain.split(".")
        if any(
            not label
            or len(label) > 63
            or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
            for label in labels
        ):
            raise serializers.ValidationError("Enter a valid domain name.")
        return domain


class ApplicationSerializer(serializers.ModelSerializer):
    applicant_name = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    profile_picture = serializers.FileField(
        required=False,
        allow_empty_file=False,
        validators=[
            validate_profile_picture_upload,
            FileExtensionValidator(["jpg", "jpeg", "png", "webp"]),
        ],
    )
    transfer_letter = serializers.FileField(
        required=False,
        allow_empty_file=False,
        validators=[
            validate_transfer_letter_upload,
            FileExtensionValidator(["pdf", "doc", "docx", "jpg", "jpeg", "png"]),
        ],
    )
    admission_photo = serializers.FileField(
        required=False, write_only=True, allow_empty_file=False,
        validators=[validate_profile_picture_upload, FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    high_school_certificate = serializers.FileField(
        required=False, write_only=True, allow_empty_file=False,
        validators=[validate_admission_document, FileExtensionValidator(["pdf", "jpg", "jpeg", "png"])],
    )
    high_school_transcript = serializers.FileField(
        required=False, write_only=True, allow_empty_file=False,
        validators=[validate_admission_document, FileExtensionValidator(["pdf", "jpg", "jpeg", "png"])],
    )
    has_admission_photo = serializers.SerializerMethodField()
    has_high_school_certificate = serializers.SerializerMethodField()
    has_high_school_transcript = serializers.SerializerMethodField()

    def get_has_admission_photo(self, application):
        return bool(application.admission_photo)

    def get_has_high_school_certificate(self, application):
        return bool(application.high_school_certificate)

    def get_has_high_school_transcript(self, application):
        return bool(application.high_school_transcript)

    class Meta:
        model = Application
        fields = "__all__"
        read_only_fields = ["tenant", "mode", "submitted_by", "created_at", "status"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        request = self.context.get("request")
        tenant = getattr(getattr(request, "user", None), "tenant", None)
        mode = self.instance.mode if self.instance else getattr(tenant, "mode", None)

        if mode == Tenant.SCHOOL:
            if any(name in attrs for name in (
                "admission_photo", "high_school_certificate", "high_school_transcript"
            )):
                raise serializers.ValidationError("University documents cannot be uploaded for school admissions.")
            first_name = attrs.get(
                "first_name", self.instance.first_name if self.instance else ""
            ).strip()
            middle_name = attrs.get(
                "middle_name", self.instance.middle_name if self.instance else ""
            ).strip()
            last_name = attrs.get(
                "last_name", self.instance.last_name if self.instance else ""
            ).strip()
            existing_name = attrs.get(
                "applicant_name", self.instance.applicant_name if self.instance else ""
            ).strip()
            if not first_name and not last_name and existing_name:
                parts = existing_name.split()
                if len(parts) > 1:
                    first_name, last_name = parts[0], parts[-1]
                    middle_name = " ".join(parts[1:-1])
            if not first_name:
                raise serializers.ValidationError({"first_name": "Enter the pupil's first name."})
            if not last_name:
                raise serializers.ValidationError({"last_name": "Enter the pupil's last name."})

            attrs["first_name"] = first_name
            attrs["middle_name"] = middle_name
            attrs["last_name"] = last_name
            attrs["applicant_name"] = " ".join(
                part for part in (first_name, middle_name, last_name) if part
            )
            attrs["requested_level"] = ""
            admission_type = attrs.get(
                "admission_type",
                self.instance.admission_type if self.instance else Application.NEW,
            )
            transfer_letter = attrs.get(
                "transfer_letter",
                self.instance.transfer_letter if self.instance else None,
            )
            if admission_type == Application.TRANSFER and not transfer_letter:
                raise serializers.ValidationError(
                    {"transfer_letter": "A transfer letter is required for transfer pupils."}
                )
        elif mode == Tenant.UNIVERSITY:
            if "profile_picture" in attrs or "transfer_letter" in attrs:
                raise serializers.ValidationError("Use the private university admission document fields.")
            errors = {}
            for name in (
                "first_name", "middle_name", "last_name", "mother_name",
                "applicant_phone", "email", "requested_level",
                "admission_photo", "high_school_certificate", "high_school_transcript",
            ):
                value = attrs.get(name, getattr(self.instance, name, None))
                if not value or (isinstance(value, str) and not value.strip()):
                    errors[name] = "This field is required."
            requested_level = attrs.get(
                "requested_level", self.instance.requested_level if self.instance else ""
            ).strip()
            if requested_level and tenant:
                from universities.models import Program
                if not Program.objects.filter(tenant=tenant, name=requested_level).exists():
                    errors["requested_level"] = "Choose a program from this institution."
            if errors:
                raise serializers.ValidationError(errors)
            for name in ("first_name", "middle_name", "last_name"):
                attrs[name] = attrs.get(name, getattr(self.instance, name, "")).strip()
            attrs["applicant_name"] = " ".join(
                attrs[name] for name in ("first_name", "middle_name", "last_name")
            )

        return attrs


class StudentSerializer(serializers.ModelSerializer):
    student_id = serializers.CharField(required=False)

    class Meta:
        model = Student
        fields = "__all__"
        read_only_fields = ["tenant", "mode", "created_at"]

    def create(self, validated_data):
        if not validated_data.get("student_id"):
            tenant = validated_data["tenant"]
            prefix = "SCH" if tenant.mode == Tenant.SCHOOL else "UNI"
            while True:
                student_id = f"{prefix}-{secrets.token_hex(4).upper()}"
                if not Student.objects.filter(tenant=tenant, student_id=student_id).exists():
                    validated_data["student_id"] = student_id
                    break
        return super().create(validated_data)

class StudentDirectorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Student
        fields = ["id", "student_id", "full_name", "level", "status", "mode"]
        read_only_fields = fields


class AcademicPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicPeriod
        fields = "__all__"
        read_only_fields = ["tenant", "mode"]


class CourseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = "__all__"
        read_only_fields = ["tenant", "mode"]


class RegistrationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Registration
        fields = "__all__"
        read_only_fields = ["tenant", "created_at"]


class AttendanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attendance
        fields = "__all__"
        read_only_fields = ["tenant"]


class GradeSerializer(serializers.ModelSerializer):
    percentage = serializers.ReadOnlyField()

    class Meta:
        model = Grade
        fields = "__all__"
        read_only_fields = ["tenant", "approved", "created_at"]


class FeePlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeePlan
        fields = "__all__"
        read_only_fields = ["tenant", "mode"]


class InvoiceSerializer(serializers.ModelSerializer):
    amount_paid = serializers.ReadOnlyField()
    balance = serializers.ReadOnlyField()

    class Meta:
        model = Invoice
        fields = "__all__"
        read_only_fields = ["tenant", "created_at"]


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = "__all__"
        read_only_fields = ["tenant", "created_at"]


class AuditEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditEvent
        fields = "__all__"
        read_only_fields = ["tenant", "actor", "created_at"]


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "role", "tenant"]
        read_only_fields = ["tenant"]


class InstitutionAccountSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    role = serializers.ChoiceField(choices=[(code, label) for code, label in User.ROLES if code != User.PLATFORM_ADMIN])
    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, min_length=12, max_length=128
    )
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    employee_id = serializers.CharField(max_length=40, required=False, allow_blank=True)
    job_title = serializers.CharField(max_length=120, required=False, allow_blank=True)
    student_id = serializers.CharField(max_length=40, required=False, allow_blank=True)
    level = serializers.CharField(max_length=120, required=False, allow_blank=True)
    existing_student_id = serializers.IntegerField(required=False, allow_null=True)
    linked_student_id = serializers.IntegerField(required=False, allow_null=True)

    def validate(self, attrs):
        request = self.context["request"]
        user = request.user
        tenant = user.tenant
        role = attrs["role"]

        if user.has_role(User.PLATFORM_ADMIN) or tenant is None:
            raise serializers.ValidationError("An institution administrator account is required.")
        if User.objects.filter(username__iexact=attrs["username"]).exists():
            raise serializers.ValidationError({"username": "This username is already in use."})
        if User.objects.filter(email__iexact=attrs["email"]).exists():
            raise serializers.ValidationError({"email": "An account with this email already exists."})
        if attrs.get("password"):
            candidate = User(
                username=attrs["username"],
                email=attrs["email"],
                first_name=attrs["first_name"],
                last_name=attrs["last_name"],
            )
            try:
                validate_password(attrs["password"], user=candidate)
            except DjangoValidationError as error:
                raise serializers.ValidationError({"password": error.messages}) from error

        if tenant.mode == Tenant.SCHOOL:
            school_roles = {
                User.PRINCIPAL,
                User.TEACHER,
                User.GUARDIAN,
                User.PUPIL,
                User.FINANCE_OFFICER,
            }
            if role not in school_roles:
                raise serializers.ValidationError({"role": "Choose a role available to a school."})
            if (
                user.has_role(User.PRINCIPAL)
                and not user.has_role(User.INSTITUTION_ADMIN)
                and role == User.PRINCIPAL
            ):
                raise serializers.ValidationError({"role": "Only the institution administrator can appoint a principal."})
            if not (user.role_codes & {User.INSTITUTION_ADMIN, User.PRINCIPAL}):
                raise serializers.ValidationError("Your role cannot create school accounts.")
        else:
            university_roles = {
                User.DEAN,
                User.DEPT_HEAD,
                User.LECTURER,
                User.ADVISER,
                User.UNI_STUDENT,
                User.FINANCE_OFFICER,
            }
            if role not in university_roles:
                raise serializers.ValidationError({"role": "Choose a role available to a university."})
            if not user.has_role(User.INSTITUTION_ADMIN):
                raise serializers.ValidationError("Only the institution administrator can create university accounts.")

        staff_roles = {
            User.PRINCIPAL,
            User.TEACHER,
            User.CLASS_TEACHER,
            User.SUBJECT_TEACHER,
            User.FINANCE_OFFICER,
            User.DEAN,
            User.DEPT_HEAD,
            User.LECTURER,
            User.ADVISER,
        }
        if role in staff_roles and not attrs.get("employee_id"):
            attrs["employee_id"] = f"EMP-{secrets.token_hex(4).upper()}"
        if role in staff_roles and Staff.objects.filter(
            tenant=tenant, employee_id=attrs["employee_id"]
        ).exists():
            raise serializers.ValidationError(
                {"employee_id": "This employee ID is already in use at this institution."}
            )
        if role in (User.PUPIL, User.UNI_STUDENT) and attrs.get("existing_student_id"):
            existing_student = Student.objects.filter(
                pk=attrs["existing_student_id"], tenant=tenant, mode=tenant.mode
            ).first()
            if existing_student is None:
                raise serializers.ValidationError(
                    {"existing_student_id": "Choose a student from this institution."}
                )
            if existing_student.user_id or (
                existing_student.person_id
                and User.objects.filter(person_id=existing_student.person_id).exists()
            ):
                raise serializers.ValidationError(
                    {"existing_student_id": "This student already has a login account."}
                )
            attrs["existing_student"] = existing_student
        elif attrs.get("existing_student_id"):
            raise serializers.ValidationError(
                {"existing_student_id": "Only a student account can be linked to a student record."}
            )
        if (
            role in (User.PUPIL, User.UNI_STUDENT)
            and not attrs.get("existing_student")
            and attrs.get("student_id")
        ):
            if Student.objects.filter(tenant=tenant, student_id=attrs["student_id"]).exists():
                raise serializers.ValidationError(
                    {"student_id": "This student ID is already in use at this institution."}
                )
        if role == User.GUARDIAN and attrs.get("linked_student_id"):
            student = Student.objects.filter(
                pk=attrs["linked_student_id"], tenant=tenant, mode=Tenant.SCHOOL
            ).first()
            if student is None:
                raise serializers.ValidationError(
                    {"linked_student_id": "Choose a pupil from this school."}
                )
            attrs["linked_student"] = student
        elif attrs.get("linked_student_id"):
            raise serializers.ValidationError(
                {"linked_student_id": "Only a guardian account can be linked to a pupil."}
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        tenant = self.context["request"].user.tenant
        linked_student = validated_data.pop("linked_student", None)
        existing_student = validated_data.pop("existing_student", None)
        validated_data.pop("existing_student_id", None)
        validated_data.pop("linked_student_id", None)
        initial_password = validated_data.pop("password", "")
        generated_password = not initial_password
        if generated_password:
            initial_password = secrets.token_urlsafe(18)
        role = validated_data.pop("role")
        phone = validated_data.pop("phone", "")
        employee_id = validated_data.pop("employee_id", "")
        job_title = validated_data.pop("job_title", "")
        student_id = validated_data.pop("student_id", "")
        level = validated_data.pop("level", "")
        full_name = f"{validated_data['first_name']} {validated_data['last_name']}".strip()
        if existing_student and existing_student.person_id:
            person = existing_student.person
            person.full_name = full_name
            person.email = validated_data["email"]
            person.phone = phone
            person.save(update_fields=["full_name", "email", "phone"])
        else:
            person = Person.objects.create(
                tenant=tenant,
                full_name=full_name,
                email=validated_data["email"],
                phone=phone,
            )
        account = User.objects.create_user(
            **validated_data,
            password=initial_password,
            role=role,
            tenant=tenant,
            person=person,
        )

        staff_roles = {
            User.PRINCIPAL,
            User.TEACHER,
            User.CLASS_TEACHER,
            User.SUBJECT_TEACHER,
            User.FINANCE_OFFICER,
            User.DEAN,
            User.DEPT_HEAD,
            User.LECTURER,
            User.ADVISER,
        }
        if role in staff_roles:
            Staff.objects.create(
                person=person,
                tenant=tenant,
                employee_id=employee_id,
                job_title=job_title,
            )
        elif role == User.GUARDIAN:
            guardian = Guardian.objects.create(person=person, tenant=tenant)
            if linked_student:
                GuardianLink.objects.create(
                    guardian=guardian,
                    student=linked_student,
                    tenant=tenant,
                    relationship="guardian",
                    is_primary=True,
                )
        elif role in (User.PUPIL, User.UNI_STUDENT):
            if existing_student:
                existing_student.person = person
                existing_student.user = account
                existing_student.full_name = full_name
                existing_student.email = account.email
                existing_student.save(
                    update_fields=["person", "user", "full_name", "email"]
                )
            else:
                if not student_id:
                    prefix = "SCH" if tenant.mode == Tenant.SCHOOL else "UNI"
                    while True:
                        student_id = f"{prefix}-{secrets.token_hex(4).upper()}"
                        if not Student.objects.filter(
                            tenant=tenant, student_id=student_id
                        ).exists():
                            break
                Student.objects.create(
                    tenant=tenant,
                    person=person,
                    user=account,
                    student_id=student_id,
                    full_name=person.full_name,
                    email=account.email,
                    mode=tenant.mode,
                    level=level,
                )

        if generated_password:
            account._temporary_password = initial_password
        return account


class InstitutionAccountReadSerializer(serializers.ModelSerializer):
    employee_id = serializers.CharField(source="person.staff_profile.employee_id", read_only=True, default="")
    job_title = serializers.CharField(source="person.staff_profile.job_title", read_only=True, default="")
    phone = serializers.CharField(source="person.phone", read_only=True, default="")

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "first_name", "last_name", "role",
            "is_active", "employee_id", "job_title", "phone",
        ]
        read_only_fields = ["id", "username", "role", "employee_id", "job_title"]


class InstitutionAccountUpdateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, min_length=12, max_length=128
    )
    phone = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=32)

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "first_name", "last_name",
            "role", "is_active", "password", "phone",
        ]
        read_only_fields = ["id", "username", "role"]

    def validate_password(self, value):
        if value:
            try:
                validate_password(value, user=self.instance)
            except DjangoValidationError as error:
                raise serializers.ValidationError(error.messages) from error
        return value

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    @transaction.atomic
    def update(self, instance, validated_data):
        password = validated_data.pop("password", "")
        phone = validated_data.pop("phone", serializers.empty)
        account = super().update(instance, validated_data)
        if account.person_id:
            person = account.person
            person.full_name = f"{account.first_name} {account.last_name}".strip()
            person.email = account.email
            update_fields = ["full_name", "email"]
            if phone is not serializers.empty:
                person.phone = phone
                update_fields.append("phone")
            person.save(update_fields=update_fields)
        if password:
            account.set_password(password)
            account.save(update_fields=["password"])
        Student.objects.filter(user=account).update(
            full_name=f"{account.first_name} {account.last_name}".strip(),
            email=account.email,
        )
        return account
