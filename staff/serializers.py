from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from departments.models import DepartmentRolePolicy, DepartmentStaffAssignment
from staff.models import EmployeeGender, JobPosition, MedicalStaff, Specialty, StaffType
from users.models import UserRole

User = get_user_model()


class SpecialtySerializer(serializers.ModelSerializer):
    doctor_count = serializers.SerializerMethodField()

    class Meta:
        model = Specialty
        fields = ["id", "name", "staff_type", "is_active", "created_at", "doctor_count"]
        read_only_fields = ["created_at"]

    def get_doctor_count(self, obj):
        return MedicalStaff.objects.filter(specialty=obj.name, is_active=True).count()


class MedicalStaffSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicalStaff
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "job_title", "specialty", "created_by")

    def validate(self, attrs):
        user = attrs.get("user", getattr(self.instance, "user", None))
        staff_type = attrs.get("staff_type", getattr(self.instance, "staff_type", None))
        license_number = attrs.get("license_number", getattr(self.instance, "license_number", None))

        if staff_type == StaffType.DOCTOR and not license_number:
            raise serializers.ValidationError("Los medicos requieren numero de licencia.")
        if user and staff_type == StaffType.DOCTOR and not user.has_any_role(UserRole.DOCTOR, UserRole.EMERGENCY_DOCTOR):
            raise serializers.ValidationError("El usuario asignado debe tener rol DOCTOR o EMERGENCY_DOCTOR.")
        return attrs


class JobPositionSerializer(serializers.ModelSerializer):
    occupied_by = serializers.CharField(source="occupied_by_name", read_only=True)

    class Meta:
        model = JobPosition
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at", "is_open", "occupied_by")


class EmployeeOnboardingSerializer(serializers.Serializer):
    # User fields
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=8)
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    is_staff = serializers.BooleanField(required=False, default=False)

    # Assignment
    department_id = serializers.IntegerField()
    job_position_id = serializers.IntegerField()
    assignment_starts_at = serializers.DateTimeField(required=False)
    assignment_is_primary = serializers.BooleanField(required=False, default=True)

    # Employee / MedicalStaff fields
    document_id = serializers.CharField(required=True)
    birth_date = serializers.DateField(required=False)
    gender = serializers.ChoiceField(choices=EmployeeGender.choices, required=False)
    phone = serializers.CharField(required=False, allow_blank=True)
    institutional_email = serializers.EmailField(required=False, allow_blank=True)
    address = serializers.CharField(required=False, allow_blank=True)
    emergency_contact = serializers.CharField(required=False, allow_blank=True)
    photo = serializers.ImageField(required=False, allow_null=True)
    hire_date = serializers.DateField(required=False)
    contract_type = serializers.ChoiceField(choices=MedicalStaff._meta.get_field("contract_type").choices, required=False)
    employment_status = serializers.ChoiceField(
        choices=MedicalStaff._meta.get_field("employment_status").choices, required=False
    )
    work_shift_type = serializers.ChoiceField(
        choices=MedicalStaff._meta.get_field("work_shift_type").choices, required=False
    )
    availability_notes = serializers.CharField(required=False, allow_blank=True)
    salary_cop = serializers.DecimalField(required=False, max_digits=12, decimal_places=2)
    license_number = serializers.CharField(required=False, allow_blank=True)
    years_experience = serializers.IntegerField(required=False, min_value=0)
    certifications = serializers.CharField(required=False, allow_blank=True)
    enabled_areas = serializers.CharField(required=False, allow_blank=True)
    fees_usd = serializers.DecimalField(required=False, max_digits=10, decimal_places=2)
    known_languages = serializers.ChoiceField(
        choices=MedicalStaff._meta.get_field("known_languages").choices,
        required=False,
    )
    about = serializers.CharField(required=False, allow_blank=True)
    country = serializers.CharField(required=False, allow_blank=True)
    state = serializers.CharField(required=False, allow_blank=True)
    city = serializers.CharField(required=False, allow_blank=True)
    pin_code = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if User.objects.filter(username=attrs["username"]).exists():
            raise serializers.ValidationError({"username": "El nombre de usuario ya existe."})
        job_position = JobPosition.objects.filter(pk=attrs["job_position_id"]).select_related("department").first()
        if not job_position:
            raise serializers.ValidationError({"job_position_id": "Cargo no encontrado."})
        if not job_position.is_active or not job_position.is_open:
            raise serializers.ValidationError({"job_position_id": "El cargo no esta disponible."})
        if job_position.department_id != attrs["department_id"]:
            raise serializers.ValidationError({"department_id": "El cargo no pertenece al departamento seleccionado."})

        allowed = DepartmentRolePolicy.objects.filter(
            department_id=attrs["department_id"],
            is_active=True,
        ).values_list("role_code", flat=True)
        if allowed and job_position.role_code not in set(allowed):
            raise serializers.ValidationError({"job_position_id": "El cargo no esta permitido en este departamento."})
        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        job_position = JobPosition.objects.select_related("department").get(pk=validated_data["job_position_id"])

        user = User(
            username=validated_data["username"],
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
            email=validated_data.get("email", ""),
            role=job_position.role_code,
            is_staff=validated_data.get("is_staff", False),
            created_by=request.user if request else None,
        )
        user.set_password(validated_data["password"])
        user.save()

        staff = MedicalStaff.objects.create(
            user=user,
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
            job_position=job_position,
            staff_type=job_position.staff_type,
            document_id=validated_data.get("document_id") or None,
            birth_date=validated_data.get("birth_date"),
            gender=validated_data.get("gender", MedicalStaff._meta.get_field("gender").default),
            phone=validated_data.get("phone", ""),
            institutional_email=validated_data.get("institutional_email") or validated_data.get("email") or None,
            address=validated_data.get("address", ""),
            emergency_contact=validated_data.get("emergency_contact", ""),
            photo=validated_data.get("photo"),
            hire_date=validated_data.get("hire_date"),
            contract_type=validated_data.get("contract_type", MedicalStaff._meta.get_field("contract_type").default),
            employment_status=validated_data.get(
                "employment_status", MedicalStaff._meta.get_field("employment_status").default
            ),
            work_shift_type=validated_data.get(
                "work_shift_type", MedicalStaff._meta.get_field("work_shift_type").default
            ),
            availability_notes=validated_data.get("availability_notes", ""),
            salary_cop=validated_data.get("salary_cop", 0),
            license_number=validated_data.get("license_number") or None,
            years_experience=validated_data.get("years_experience", 0),
            certifications=validated_data.get("certifications", ""),
            enabled_areas=validated_data.get("enabled_areas", ""),
            fees_usd=validated_data.get("fees_usd", 0),
            known_languages=validated_data.get("known_languages", ""),
            about=validated_data.get("about", ""),
            country=validated_data.get("country", ""),
            state=validated_data.get("state", ""),
            city=validated_data.get("city", ""),
            pin_code=validated_data.get("pin_code", ""),
            created_by=request.user if request else None,
        )

        DepartmentStaffAssignment.objects.create(
            department=job_position.department,
            staff=staff,
            role_title=job_position.title,
            starts_at=validated_data.get("assignment_starts_at") or timezone.now(),
            is_primary=validated_data.get("assignment_is_primary", True),
            is_active=True,
        )

        return {
            "user_id": user.id,
            "staff_id": staff.id,
            "job_position_id": job_position.id,
            "department_id": job_position.department_id,
        }


class EmployeePreOnboardingSerializer(serializers.Serializer):
    department_id = serializers.IntegerField()
    job_position_id = serializers.IntegerField()
    assignment_starts_at = serializers.DateTimeField(required=False)
    assignment_is_primary = serializers.BooleanField(required=False, default=True)

    first_name = serializers.CharField(required=True)
    last_name = serializers.CharField(required=True)
    document_id = serializers.CharField(required=True)
    birth_date = serializers.DateField(required=False)
    gender = serializers.ChoiceField(choices=EmployeeGender.choices, required=False)
    phone = serializers.CharField(required=False, allow_blank=True)
    institutional_email = serializers.EmailField(required=False, allow_blank=True)
    address = serializers.CharField(required=False, allow_blank=True)
    emergency_contact = serializers.CharField(required=False, allow_blank=True)
    photo = serializers.ImageField(required=False, allow_null=True)
    hire_date = serializers.DateField(required=False)
    contract_type = serializers.ChoiceField(choices=MedicalStaff._meta.get_field("contract_type").choices, required=False)
    employment_status = serializers.ChoiceField(
        choices=MedicalStaff._meta.get_field("employment_status").choices, required=False
    )
    work_shift_type = serializers.ChoiceField(
        choices=MedicalStaff._meta.get_field("work_shift_type").choices, required=False
    )
    availability_notes = serializers.CharField(required=False, allow_blank=True)
    salary_cop = serializers.DecimalField(required=False, max_digits=12, decimal_places=2)
    license_number = serializers.CharField(required=False, allow_blank=True)
    years_experience = serializers.IntegerField(required=False, min_value=0)
    certifications = serializers.CharField(required=False, allow_blank=True)
    enabled_areas = serializers.CharField(required=False, allow_blank=True)
    fees_usd = serializers.DecimalField(required=False, max_digits=10, decimal_places=2)
    known_languages = serializers.ChoiceField(
        choices=MedicalStaff._meta.get_field("known_languages").choices,
        required=False,
    )
    about = serializers.CharField(required=False, allow_blank=True)
    country = serializers.CharField(required=False, allow_blank=True)
    state = serializers.CharField(required=False, allow_blank=True)
    city = serializers.CharField(required=False, allow_blank=True)
    pin_code = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        job_position = JobPosition.objects.filter(pk=attrs["job_position_id"]).select_related("department").first()
        if not job_position:
            raise serializers.ValidationError({"job_position_id": "Cargo no encontrado."})
        if not job_position.is_active or not job_position.is_open:
            raise serializers.ValidationError({"job_position_id": "El cargo no esta disponible."})
        if job_position.department_id != attrs["department_id"]:
            raise serializers.ValidationError({"department_id": "El cargo no pertenece al departamento seleccionado."})
        allowed = DepartmentRolePolicy.objects.filter(
            department_id=attrs["department_id"],
            is_active=True,
        ).values_list("role_code", flat=True)
        if allowed and job_position.role_code not in set(allowed):
            raise serializers.ValidationError({"job_position_id": "El cargo no esta permitido en este departamento."})
        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        job_position = JobPosition.objects.select_related("department").get(pk=validated_data["job_position_id"])

        staff = MedicalStaff.objects.create(
            user=None,
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
            job_position=job_position,
            staff_type=job_position.staff_type,
            document_id=validated_data.get("document_id") or None,
            birth_date=validated_data.get("birth_date"),
            gender=validated_data.get("gender", MedicalStaff._meta.get_field("gender").default),
            phone=validated_data.get("phone", ""),
            institutional_email=validated_data.get("institutional_email") or None,
            address=validated_data.get("address", ""),
            emergency_contact=validated_data.get("emergency_contact", ""),
            photo=validated_data.get("photo"),
            hire_date=validated_data.get("hire_date"),
            contract_type=validated_data.get("contract_type", MedicalStaff._meta.get_field("contract_type").default),
            employment_status=validated_data.get(
                "employment_status", MedicalStaff._meta.get_field("employment_status").default
            ),
            work_shift_type=validated_data.get(
                "work_shift_type", MedicalStaff._meta.get_field("work_shift_type").default
            ),
            availability_notes=validated_data.get("availability_notes", ""),
            salary_cop=validated_data.get("salary_cop", 0),
            license_number=validated_data.get("license_number") or None,
            years_experience=validated_data.get("years_experience", 0),
            certifications=validated_data.get("certifications", ""),
            enabled_areas=validated_data.get("enabled_areas", ""),
            fees_usd=validated_data.get("fees_usd", 0),
            known_languages=validated_data.get("known_languages", ""),
            about=validated_data.get("about", ""),
            country=validated_data.get("country", ""),
            state=validated_data.get("state", ""),
            city=validated_data.get("city", ""),
            pin_code=validated_data.get("pin_code", ""),
            created_by=request.user if request else None,
        )

        DepartmentStaffAssignment.objects.create(
            department=job_position.department,
            staff=staff,
            role_title=job_position.title,
            starts_at=validated_data.get("assignment_starts_at") or timezone.now(),
            is_primary=validated_data.get("assignment_is_primary", True),
            is_active=True,
        )

        return {
            "staff_id": staff.id,
            "job_position_id": job_position.id,
            "department_id": job_position.department_id,
        }


class ProvisionUserSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=8)
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    is_staff = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        staff = self.context.get("staff")
        if not staff:
            raise serializers.ValidationError("Empleado no encontrado.")
        if staff.user_id:
            raise serializers.ValidationError("Este empleado ya tiene usuario asignado.")
        if User.objects.filter(username=attrs["username"]).exists():
            raise serializers.ValidationError({"username": "El nombre de usuario ya existe."})
        if not staff.job_position_id:
            raise serializers.ValidationError("El empleado no tiene un cargo asignado.")
        first_name = attrs.get("first_name") or staff.first_name
        last_name = attrs.get("last_name") or staff.last_name
        if not first_name or not last_name:
            raise serializers.ValidationError("Nombre y apellido son obligatorios.")
        return attrs

    def create(self, validated_data):
        request = self.context.get("request")
        staff = self.context["staff"]
        job_position = staff.job_position

        user = User(
            username=validated_data["username"],
            first_name=validated_data.get("first_name") or staff.first_name,
            last_name=validated_data.get("last_name") or staff.last_name,
            email=validated_data.get("email") or staff.institutional_email or "",
            role=job_position.role_code,
            is_staff=validated_data.get("is_staff", False),
            created_by=request.user if request else None,
        )
        user.set_password(validated_data["password"])
        user.save()

        staff.user = user
        staff.save()

        return {"user_id": user.id, "staff_id": staff.id, "role": user.role}
