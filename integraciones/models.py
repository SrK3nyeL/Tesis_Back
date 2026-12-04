import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone


class CredencialAPI(models.Model):
    """Credencial revocable para sistemas, separada de los tokens de usuarios humanos."""

    SCOPES = {"validate", "predict", "batch"}

    nombre = models.CharField(max_length=120)
    prefijo = models.CharField(max_length=16, unique=True, db_index=True)
    secreto_hash = models.CharField(max_length=256)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="credenciales_api"
    )
    alcances = models.JSONField(default=list)
    activa = models.BooleanField(default=True, db_index=True)
    expira_en = models.DateTimeField(null=True, blank=True)
    ultimo_uso_en = models.DateTimeField(null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado_en"]
        verbose_name = "credencial API"
        verbose_name_plural = "credenciales API"

    @classmethod
    def generar(cls, *, usuario, nombre, alcances, expira_en=None):
        scopes = sorted(set(alcances))
        invalid = set(scopes) - cls.SCOPES
        if invalid:
            raise ValueError(f"Alcances no reconocidos: {', '.join(sorted(invalid))}")
        prefix = secrets.token_hex(5)
        secret = secrets.token_urlsafe(32)
        credential = cls.objects.create(
            nombre=nombre,
            prefijo=prefix,
            secreto_hash=make_password(secret),
            usuario=usuario,
            alcances=scopes,
            expira_en=expira_en,
        )
        return credential, f"ci_{prefix}.{secret}"

    def verificar_secreto(self, secret):
        return check_password(secret, self.secreto_hash)

    @property
    def expirada(self):
        return bool(self.expira_en and self.expira_en <= timezone.now())

    def __str__(self):
        return f"{self.nombre} ({self.prefijo})"


class RegistroAuditoria(models.Model):
    """Bitacora sin cuerpos ni secretos para reconstruir operaciones sensibles."""

    class Resultado(models.TextChoices):
        EXITOSO = "exitoso", "Exitoso"
        RECHAZADO = "rechazado", "Rechazado"
        ERROR = "error", "Error"

    evento = models.CharField(max_length=60, db_index=True)
    resultado = models.CharField(max_length=12, choices=Resultado.choices, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="eventos_auditoria",
    )
    credencial_prefijo = models.CharField(max_length=16, blank=True)
    request_id = models.CharField(max_length=100, blank=True, db_index=True)
    recurso = models.CharField(max_length=60, blank=True)
    recurso_id = models.CharField(max_length=64, blank=True)
    detalle = models.JSONField(default=dict, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-creado_en"]
        indexes = [models.Index(fields=["evento", "-creado_en"])]
        verbose_name = "registro de auditoria"
        verbose_name_plural = "registros de auditoria"

    def __str__(self):
        return f"{self.evento}: {self.resultado}"
