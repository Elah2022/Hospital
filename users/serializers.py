from django.contrib.auth import get_user_model
from rest_framework import serializers

from departments.models import DepartmentRolePolicy
from users.models import UserRole

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=8)
    department_id = serializers.IntegerField(write_only=True, required=False)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "password",
            "first_name",
            "last_name",
            "email",
            "role",
            "is_active",
            "date_joined",
            "department_id",
        )
        read_only_fields = ("date_joined",)

    def validate(self, attrs):
        department_id = attrs.get("department_id")
        role = attrs.get("role", getattr(self.instance, "role", None))
        if department_id and role:
            allowed_roles = DepartmentRolePolicy.objects.filter(
                department_id=department_id,
                is_active=True,
            ).values_list("role_code", flat=True)
            if allowed_roles and role not in set(allowed_roles):
                raise serializers.ValidationError(
                    {"role": "El rol seleccionado no esta permitido para ese departamento."}
                )
        if role and role not in [choice[0] for choice in UserRole.choices]:
            raise serializers.ValidationError({"role": "Rol invalido."})
        return attrs

    def create(self, validated_data):
        validated_data.pop("department_id", None)
        password = validated_data.pop("password", None)
        user = User(**validated_data)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save()
        return user

    def update(self, instance, validated_data):
        validated_data.pop("department_id", None)
        password = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance
