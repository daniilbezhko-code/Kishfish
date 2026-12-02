from rest_framework import authentication, exceptions

from ..models import ApiKey


class ApiKeyPrincipal:
    """Минимальный «пользователь» для запросов, аутентифицированных API-ключом."""

    is_authenticated = True
    is_anonymous = False
    is_staff = False
    is_superuser = False

    def __init__(self, key):
        self.key = key
        self.username = f"api:{key.name}"

    def get_username(self):
        return self.username

    def __str__(self):
        return self.username


class ApiKeyAuthentication(authentication.BaseAuthentication):
    """Authorization: Bearer <ключ>  или  X-API-Key: <ключ>."""

    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).split()
        raw = None
        if header and header[0].lower() == self.keyword.lower().encode():
            if len(header) != 2:
                raise exceptions.AuthenticationFailed("Неверный формат заголовка Authorization.")
            try:
                raw = header[1].decode()
            except UnicodeError:
                raise exceptions.AuthenticationFailed("Неверный API-ключ.")
        else:
            raw = request.META.get("HTTP_X_API_KEY")
        if not raw:
            return None
        key = ApiKey.authenticate(raw)
        if key is None:
            raise exceptions.AuthenticationFailed("Неверный, просроченный или отключённый API-ключ.")
        return ApiKeyPrincipal(key), key

    def authenticate_header(self, request):
        return self.keyword
