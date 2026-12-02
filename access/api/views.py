from contextlib import contextmanager

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.utils.dateparse import parse_datetime
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import services
from ..models import LEVEL_RANK, AccessGrant, ApiKey, AuditLog, Department, Employee, Resource
from .serializers import (
    AccessGrantSerializer,
    AuditLogSerializer,
    DepartmentSerializer,
    EmployeeSerializer,
    GrantCreateSerializer,
    ResourceSerializer,
)


def get_actor(request):
    """(пользователь Django | None, текстовая метка) для журнала аудита."""
    if isinstance(request.auth, ApiKey):
        return None, f"api:{request.auth.name}"
    return request.user, request.user.get_username()


@contextmanager
def api_errors():
    try:
        yield
    except DjangoValidationError as exc:
        raise ValidationError({"detail": exc.messages})


def parse_dt_param(request, name):
    raw = request.query_params.get(name)
    if not raw:
        return None
    value = parse_datetime(raw)
    if value is None:
        raise ValidationError({name: "Ожидается дата и время в формате ISO 8601."})
    return value


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer


class EmployeeViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    """Сотрудников не удаляют, а увольняют (POST /employees/{id}/dismiss/): так сохраняется история."""

    serializer_class = EmployeeSerializer

    def get_queryset(self):
        qs = Employee.objects.select_related("department")
        p = self.request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("department"):
            qs = qs.filter(department_id=p["department"])
        if p.get("q"):
            q = p["q"]
            qs = qs.filter(
                Q(full_name__icontains=q) | Q(email__icontains=q) | Q(external_id__icontains=q)
            )
        since = parse_dt_param(self.request, "updated_since")
        if since:
            qs = qs.filter(updated_at__gte=since)
        return qs.order_by("full_name", "id")

    @action(detail=True, methods=["get"])
    def access(self, request, pk=None):
        grants = self.get_object().grants.active().select_related("employee", "resource")
        return Response(AccessGrantSerializer(grants, many=True).data)

    @action(detail=True, methods=["post"])
    def dismiss(self, request, pk=None):
        employee = self.get_object()
        user, label = get_actor(request)
        employee.status = Employee.Status.DISMISSED
        employee.save()  # все доступы отзываются в Employee.save()
        services.log(
            AuditLog.Action.EMPLOYEE_DISMISSED,
            actor_user=user,
            actor_label=label,
            employee=employee,
        )
        return Response(self.get_serializer(employee).data)


class ResourceViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    """Ресурсы не удаляют, а отключают (is_active=false)."""

    serializer_class = ResourceSerializer

    def get_queryset(self):
        qs = Resource.objects.all()
        p = self.request.query_params
        if p.get("kind"):
            qs = qs.filter(kind=p["kind"])
        if p.get("is_active") in ("true", "false"):
            qs = qs.filter(is_active=p["is_active"] == "true")
        return qs.order_by("name", "id")

    @action(detail=True, methods=["get"])
    def access(self, request, pk=None):
        grants = self.get_object().grants.active().select_related("employee", "resource")
        return Response(AccessGrantSerializer(grants, many=True).data)


class GrantViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = AccessGrantSerializer

    def get_queryset(self):
        qs = AccessGrant.objects.select_related("employee", "resource")
        p = self.request.query_params
        if p.get("employee"):
            qs = qs.filter(employee_id=p["employee"])
        if p.get("resource"):
            qs = qs.filter(resource_id=p["resource"])
        if p.get("level"):
            qs = qs.filter(level=p["level"])
        if p.get("active") in ("true", "false"):
            active_ids = AccessGrant.objects.active().values("pk")
            if p["active"] == "true":
                qs = qs.filter(pk__in=active_ids)
            else:
                qs = qs.exclude(pk__in=active_ids)
        return qs.order_by("-granted_at", "-id")

    def create(self, request, *args, **kwargs):
        serializer = GrantCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user, label = get_actor(request)
        with api_errors():
            grant = services.grant_access(
                employee=data["employee"],
                resource=data["resource"],
                level=data["level"],
                reason=data["reason"],
                expires_at=data["expires_at"],
                actor_user=user,
                actor_label=label,
            )
        return Response(AccessGrantSerializer(grant).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        grant = self.get_object()
        user, label = get_actor(request)
        with api_errors():
            services.revoke_access(
                grant,
                reason=str(request.data.get("reason", "")),
                actor_user=user,
                actor_label=label,
            )
        return Response(AccessGrantSerializer(grant).data)


class AuditViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        qs = AuditLog.objects.all()
        p = self.request.query_params
        if p.get("employee"):
            qs = qs.filter(employee_id=p["employee"])
        if p.get("resource"):
            qs = qs.filter(resource_id=p["resource"])
        if p.get("action"):
            qs = qs.filter(action=p["action"])
        since = parse_dt_param(self.request, "since")
        if since:
            qs = qs.filter(created_at__gte=since)
        return qs


class AccessCheckView(APIView):
    """GET /api/v1/access/check/?employee=<email|external_id|id>&resource=<slug|id>&level=read

    Всегда отвечает 200 с полями allowed / reason: удобно подключать к шлюзам и скриптам."""

    def get(self, request):
        p = request.query_params
        if not p.get("employee") or not p.get("resource"):
            raise ValidationError({"detail": "Укажите параметры employee и resource."})
        level = p.get("level", "read")
        if level not in LEVEL_RANK:
            raise ValidationError({"level": f"Допустимые значения: {', '.join(LEVEL_RANK)}."})
        employee = services.find_employee(p["employee"])
        resource = services.find_resource(p["resource"])
        result = services.check_access(employee, resource, level)
        return Response({"employee": p["employee"], "resource": p["resource"], "required_level": level, **result})
