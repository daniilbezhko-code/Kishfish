from rest_framework.permissions import SAFE_METHODS, BasePermission

from ..models import ApiKey


class IntegrationPermission(BasePermission):
    """API-ключ: чтение всегда, запись только если у ключа can_write.
    Сессия Django: чтение для любого вошедшего, запись только для staff."""

    message = "Недостаточно прав для этого действия."

    def has_permission(self, request, view):
        key = request.auth
        if isinstance(key, ApiKey):
            return request.method in SAFE_METHODS or key.can_write
        user = request.user
        if not (user and user.is_authenticated):
            return False
        return request.method in SAFE_METHODS or bool(user.is_staff)
