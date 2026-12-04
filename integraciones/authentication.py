from datetime import timedelta

from django.utils import timezone
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from .models import CredencialAPI


class ApiKeyAuthentication(BaseAuthentication):
    keyword = b"apikey"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != self.keyword:
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Formato esperado: Authorization: ApiKey ci_prefijo.secreto")
        try:
            raw_key = parts[1].decode("ascii")
            identifier, secret = raw_key.split(".", 1)
        except (UnicodeDecodeError, ValueError):
            raise AuthenticationFailed("Credencial API mal formada.")
        if not identifier.startswith("ci_"):
            raise AuthenticationFailed("Credencial API mal formada.")
        try:
            credential = CredencialAPI.objects.select_related("usuario").get(
                prefijo=identifier[3:], activa=True
            )
        except CredencialAPI.DoesNotExist:
            raise AuthenticationFailed("Credencial API inválida o revocada.")
        if credential.expirada or not credential.usuario.is_active:
            raise AuthenticationFailed("Credencial API expirada o usuario inactivo.")
        if not credential.verificar_secreto(secret):
            raise AuthenticationFailed("Credencial API inválida o revocada.")
        now = timezone.now()
        if not credential.ultimo_uso_en or now - credential.ultimo_uso_en >= timedelta(minutes=5):
            CredencialAPI.objects.filter(pk=credential.pk).update(ultimo_uso_en=now)
            credential.ultimo_uso_en = now
        return credential.usuario, credential

    def authenticate_header(self, request):
        return "ApiKey"


class ApiKeyAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "integraciones.authentication.ApiKeyAuthentication"
    name = "ApiKeyAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization",
            "description": "Formato: ApiKey ci_<prefijo>.<secreto>.",
        }
