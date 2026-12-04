from django.db import connection
from django.urls import reverse
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from drf_spectacular.utils import OpenApiTypes, extend_schema

from predicciones.services.model_service import ChurnModelService, ModeloNoDisponible


@extend_schema(tags=["Estado"], responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    """Comprobacion liviana para despliegues y pruebas de humo."""
    try:
        connection.ensure_connection()
        database, status_code = "ok", 200
    except Exception:
        database, status_code = "error", 503
    return Response(
        {"status": "ok" if status_code == 200 else "degraded", "database": database, "time": timezone.now()},
        status=status_code,
    )


@extend_schema(tags=["Estado"], responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([AllowAny])
def readiness(request):
    """Comprueba dependencias necesarias para aceptar predicciones."""
    checks = {"database": "ok", "model": "ok"}
    version = None
    try:
        connection.ensure_connection()
    except Exception:
        checks["database"] = "error"
    try:
        artifact = ChurnModelService.artifact()
        version = artifact["version"]
    except (ModeloNoDisponible, OSError, ValueError):
        checks["model"] = "error"
    ready = all(value == "ok" for value in checks.values())
    return Response(
        {"status": "ready" if ready else "not_ready", "checks": checks, "model_version": version},
        status=200 if ready else 503,
    )


@extend_schema(tags=["Estado"], responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([AllowAny])
def api_root(request):
    return Response(
        {
            "nombre": "API de prediccion de abandono de clientes",
            "version": "1.2.0",
            "autenticacion": request.build_absolute_uri(reverse("usuarios:login")),
            "integracion": request.build_absolute_uri(reverse("integraciones:index")),
            "esquema_datos": request.build_absolute_uri(reverse("integraciones:schema")),
            "plantilla_csv": request.build_absolute_uri(reverse("integraciones:csv-template")),
            "openapi": request.build_absolute_uri(reverse("openapi-schema")),
            "swagger": request.build_absolute_uri(reverse("swagger-ui")),
            "redoc": request.build_absolute_uri(reverse("redoc")),
            "salud": request.build_absolute_uri(reverse("health")),
            "readiness": request.build_absolute_uri(reverse("readiness")),
        }
    )
