from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed


class ExpiringTokenAuthentication(TokenAuthentication):
    """Token humano con vigencia configurable y revocacion inmediata."""

    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        ttl = timedelta(hours=settings.API_TOKEN_TTL_HOURS)
        if token.created + ttl <= timezone.now():
            token.delete()
            raise AuthenticationFailed("El token ha expirado. Inicie sesion nuevamente.")
        return user, token


class ExpiringTokenAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "usuarios.authentication.ExpiringTokenAuthentication"
    name = "TokenAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization",
            "description": "Formato: Token <credencial>. Vigencia configurable por API_TOKEN_TTL_HOURS.",
        }
