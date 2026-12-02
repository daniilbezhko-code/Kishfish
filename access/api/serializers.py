from rest_framework import serializers

from .. import services
from ..models import AccessGrant, AuditLog, Department, Employee, Resource


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name"]


class EmployeeSerializer(serializers.ModelSerializer):
    department_name = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = [
            "id", "external_id", "full_name", "email", "position",
            "department", "department_name", "status", "hired_at",
            "dismissed_at", "created_at", "updated_at",
        ]
        read_only_fields = ["dismissed_at", "created_at", "updated_at"]

    def get_department_name(self, obj):
        return obj.department.name if obj.department_id else None

    def validate_external_id(self, value):
        return value or None

    def validate_email(self, value):
        return value.strip().lower()


class ResourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Resource
        fields = ["id", "name", "slug", "kind", "description", "owner", "risk_level", "is_active", "created_at"]
        read_only_fields = ["created_at"]


class AccessGrantSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    employee_email = serializers.CharField(source="employee.email", read_only=True)
    resource_name = serializers.CharField(source="resource.name", read_only=True)
    resource_slug = serializers.CharField(source="resource.slug", read_only=True)
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = AccessGrant
        fields = [
            "id", "employee", "employee_name", "employee_email",
            "resource", "resource_name", "resource_slug",
            "level", "reason", "granted_by_label", "granted_at", "expires_at",
            "revoked_at", "revoked_by_label", "revoke_reason", "is_active",
        ]
        read_only_fields = fields


class GrantCreateSerializer(serializers.Serializer):
    employee = serializers.CharField(help_text="id, email или внешний ID сотрудника")
    resource = serializers.CharField(help_text="slug или id ресурса")
    level = serializers.ChoiceField(choices=AccessGrant.Level.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    expires_at = serializers.DateTimeField(required=False, allow_null=True, default=None)

    def validate_employee(self, value):
        obj = services.find_employee(value)
        if obj is None:
            raise serializers.ValidationError("Сотрудник не найден.")
        return obj

    def validate_resource(self, value):
        obj = services.find_resource(value)
        if obj is None:
            raise serializers.ValidationError("Ресурс не найден.")
        return obj


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ["id", "action", "actor_label", "employee", "resource", "details", "created_at"]
