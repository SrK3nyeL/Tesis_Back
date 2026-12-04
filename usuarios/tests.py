from datetime import timedelta

from django.test import override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import Usuario


class AutenticacionTests(APITestCase):
    def setUp(self):
        self.user = Usuario.objects.create_user(
            username="analista", email="analista@example.com", password="ClaveSegura123!"
        )

    def test_login_y_logout_revocan_token(self):
        """CP-01 y CP-11: acceso valido, revocacion y rechazo posterior."""
        response = self.client.post("/api/v1/auth/login/", {"username": "analista", "password": "ClaveSegura123!"})
        self.assertEqual(response.status_code, 200)
        token = response.data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(self.client.get("/api/v1/auth/perfil/").status_code, 200)
        self.assertEqual(self.client.post("/api/v1/auth/logout/").status_code, 204)
        self.assertFalse(Token.objects.filter(user=self.user).exists())
        self.assertEqual(self.client.get("/api/v1/auth/perfil/").status_code, 401)

    def test_rechaza_credenciales_invalidas_y_cuenta_inactiva(self):
        """CP-01: credenciales incorrectas o cuenta inactiva no acceden."""
        self.assertEqual(self.client.post("/api/v1/auth/login/", {"username": "analista", "password": "mal"}).status_code, 401)
        self.user.is_active = False
        self.user.save()
        response = self.client.post("/api/v1/auth/login/", {"username": "analista", "password": "ClaveSegura123!"})
        self.assertEqual(response.status_code, 401)

    def test_endpoint_protegido_requiere_autenticacion(self):
        """CP-11: los recursos protegidos no aceptan solicitudes anonimas."""
        self.assertEqual(self.client.get("/api/v1/clientes/").status_code, 401)

    def test_rol_administrador_personalizado_administra_api_sin_is_staff(self):
        admin = Usuario.objects.create_user(
            username="adminrol", email="adminrol@example.com", password="ClaveAdmin123!",
            rol=Usuario.Rol.ADMINISTRADOR,
        )
        self.client.force_authenticate(admin)
        response = self.client.get("/api/v1/auth/usuarios/")
        self.assertEqual(response.status_code, 200)

    def test_nuevo_login_rota_token_anterior(self):
        first = self.client.post("/api/v1/auth/login/", {"username": "analista", "password": "ClaveSegura123!"})
        second = self.client.post("/api/v1/auth/login/", {"username": "analista", "password": "ClaveSegura123!"})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertNotEqual(first.data["token"], second.data["token"])
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {first.data['token']}")
        self.assertEqual(self.client.get("/api/v1/auth/perfil/").status_code, 401)

    @override_settings(API_TOKEN_TTL_HOURS=1)
    def test_token_humano_expira_y_se_revoca(self):
        token = Token.objects.create(user=self.user)
        Token.objects.filter(pk=token.pk).update(created=timezone.now() - timedelta(hours=2))
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = self.client.get("/api/v1/auth/perfil/")
        self.assertEqual(response.status_code, 401)
        self.assertFalse(Token.objects.filter(pk=token.pk).exists())
