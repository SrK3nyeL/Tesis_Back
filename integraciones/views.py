import csv
import io
import logging

from django.conf import settings
from django.db import IntegrityError
from django.http import HttpResponse
from django.urls import reverse
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema

from predicciones.models import LotePrediccion, Prediccion
from predicciones.serializers import LotePrediccionSerializer, PrediccionEntradaSerializer, PrediccionSerializer
from predicciones.services.model_service import ModeloNoDisponible
from predicciones.services.prediction_service import guardar_prediccion, procesar_lote

from .schema import CSV_COLUMNS, DATA_FIELDS, EXAMPLE_PAYLOAD, csv_header_errors, schema_document
from .permissions import TieneAlcanceIntegracion
from .request_id import get_request_id, payload_hash
from .audit import registrar_evento
from .models import RegistroAuditoria

API_VERSION = "1.0"
logger = logging.getLogger("integraciones")


def _integration_response(payload, request_id, *, status_code=200):
    response = Response(payload, status=status_code)
    response["X-Request-ID"] = request_id
    response["X-API-Version"] = API_VERSION
    response["Cache-Control"] = "no-store"
    return response


class IntegrationIndexView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(tags=["Integracion"], responses=OpenApiTypes.OBJECT)
    def get(self, request):
        absolute = lambda name: request.build_absolute_uri(reverse(name))
        return Response({
            "name": "Churn Intelligence Integration API",
            "version": API_VERSION,
            "authentication": {
                "types": ["Token", "ApiKey"],
                "login": absolute("usuarios:login"),
                "human_header": "Authorization: Token <token>",
                "system_header": "Authorization: ApiKey ci_<prefijo>.<secreto>",
            },
            "endpoints": {
                "schema": absolute("integraciones:schema"),
                "csv_template": absolute("integraciones:csv-template"),
                "validate": absolute("integraciones:validate"),
                "predict": absolute("integraciones:predict"),
                "batch": absolute("integraciones:batch"),
                "health": absolute("health"),
                "readiness": absolute("readiness"),
            },
        })


class DataSchemaView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(tags=["Integracion"], responses=OpenApiTypes.OBJECT)
    def get(self, request):
        document = schema_document()
        document["field_count"] = len(DATA_FIELDS)
        document["max_batch_rows"] = settings.CHURN_MAX_BATCH_ROWS
        document["max_upload_bytes"] = settings.CHURN_MAX_UPLOAD_BYTES
        return Response(document)


class CsvTemplateView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(tags=["Integracion"], responses={(200, "text/csv"): OpenApiTypes.BINARY})
    def get(self, request):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="plantilla_clientes_churn.csv"'
        response.write("\ufeff")
        writer = csv.DictWriter(response, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerow(EXAMPLE_PAYLOAD)
        return response


class ValidatePayloadView(APIView):
    permission_classes = [IsAuthenticated, TieneAlcanceIntegracion]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "integration"
    required_scope = "validate"

    @extend_schema(tags=["Integracion"], request=PrediccionEntradaSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        request_id = get_request_id(request)
        serializer = PrediccionEntradaSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        normalized = PrediccionEntradaSerializer.model_payload(serializer.validated_data)
        registrar_evento(
            evento="integracion.validada", resultado=RegistroAuditoria.Resultado.EXITOSO,
            request=request, request_id=request_id, recurso="contrato_datos",
        )
        return _integration_response({
            "request_id": request_id,
            "valid": True,
            "message": "Los datos cumplen el contrato y pueden enviarse a predicción.",
            "normalized_data": normalized,
        }, request_id)


class ExternalPredictionView(APIView):
    permission_classes = [IsAuthenticated, TieneAlcanceIntegracion]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "integration"
    required_scope = "predict"

    @extend_schema(tags=["Integracion"], request=PrediccionEntradaSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        request_id = get_request_id(request)
        serializer = PrediccionEntradaSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        normalized = PrediccionEntradaSerializer.model_payload(serializer.validated_data)
        fingerprint = payload_hash({
            "customerID": serializer.validated_data.get("customerID", ""),
            "cliente": getattr(serializer.validated_data.get("cliente"), "pk", None),
            "features": normalized,
        })
        existing = Prediccion.objects.filter(creado_por=request.user, request_id=request_id).first()
        if existing:
            if existing.request_hash != fingerprint:
                registrar_evento(
                    evento="prediccion.conflicto", resultado=RegistroAuditoria.Resultado.RECHAZADO,
                    request=request, request_id=request_id, recurso="prediccion", recurso_id=existing.pk,
                )
                return _integration_response({
                    "request_id": request_id,
                    "status": "conflict",
                    "detail": "X-Request-ID ya fue utilizado con datos diferentes.",
                }, request_id, status_code=status.HTTP_409_CONFLICT)
            logger.info("prediction_replayed request_id=%s user_id=%s", request_id, request.user.pk)
            registrar_evento(
                evento="prediccion.repetida", resultado=RegistroAuditoria.Resultado.EXITOSO,
                request=request, request_id=request_id, recurso="prediccion", recurso_id=existing.pk,
            )
            return _integration_response({
                "request_id": request_id,
                "status": "processed",
                "replayed": True,
                "result": PrediccionSerializer(existing).data,
            }, request_id)
        try:
            prediction = guardar_prediccion(
                user=request.user,
                validated_data=serializer.validated_data,
                request_id=request_id,
                request_hash=fingerprint,
            )
        except IntegrityError:
            prediction = Prediccion.objects.filter(creado_por=request.user, request_id=request_id).first()
            if prediction and prediction.request_hash == fingerprint:
                return _integration_response({
                    "request_id": request_id,
                    "status": "processed",
                    "replayed": True,
                    "result": PrediccionSerializer(prediction).data,
                }, request_id)
            raise
        except ModeloNoDisponible as exc:
            logger.warning("prediction_unavailable request_id=%s user_id=%s", request_id, request.user.pk)
            return _integration_response({
                "request_id": request_id,
                "status": "unavailable",
                "detail": str(exc),
            }, request_id, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
        logger.info("prediction_created request_id=%s user_id=%s prediction_id=%s", request_id, request.user.pk, prediction.pk)
        registrar_evento(
            evento="prediccion.creada", resultado=RegistroAuditoria.Resultado.EXITOSO,
            request=request, request_id=request_id, recurso="prediccion", recurso_id=prediction.pk,
            detalle={"version_modelo": prediction.version_modelo.version},
        )
        return _integration_response({
            "request_id": request_id,
            "status": "processed",
            "replayed": False,
            "result": PrediccionSerializer(prediction).data,
        }, request_id, status_code=status.HTTP_201_CREATED)


class ExternalBatchView(APIView):
    parser_classes = (MultiPartParser, FormParser, JSONParser)
    permission_classes = [IsAuthenticated, TieneAlcanceIntegracion]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "integration_batch"
    required_scope = "batch"

    @extend_schema(tags=["Integracion"], request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        request_id = get_request_id(request)
        uploaded = request.FILES.get("archivo")
        if uploaded:
            if not uploaded.name.lower().endswith(".csv"):
                return _integration_response({"request_id": request_id, "detail": "El archivo debe ser CSV."}, request_id, status_code=400)
            if uploaded.size > settings.CHURN_MAX_UPLOAD_BYTES:
                return _integration_response({"request_id": request_id, "detail": "El archivo supera el tamaño máximo permitido."}, request_id, status_code=400)
            try:
                reader = csv.DictReader(io.StringIO(uploaded.read().decode("utf-8-sig")))
                header_errors = csv_header_errors(reader.fieldnames)
                if header_errors["missing"] or header_errors["unexpected"]:
                    return _integration_response({
                        "request_id": request_id,
                        "detail": "La cabecera no coincide con el contrato CSV.",
                        "missing_columns": header_errors["missing"],
                        "unexpected_columns": header_errors["unexpected"],
                    }, request_id, status_code=400)
                rows = list(reader)
            except UnicodeDecodeError:
                return _integration_response({"request_id": request_id, "detail": "El CSV debe usar UTF-8."}, request_id, status_code=400)
            file_name, first_row = uploaded.name, 2
        else:
            rows = request.data.get("registros", [])
            file_name, first_row = "integracion-json", 1
        if not isinstance(rows, list) or not rows:
            return _integration_response({"request_id": request_id, "detail": "Envíe un CSV o una lista no vacía en registros."}, request_id, status_code=400)
        if len(rows) > settings.CHURN_MAX_BATCH_ROWS:
            return _integration_response({"request_id": request_id, "detail": f"Máximo permitido: {settings.CHURN_MAX_BATCH_ROWS} filas."}, request_id, status_code=400)

        fingerprint = payload_hash(rows)
        existing = LotePrediccion.objects.filter(creado_por=request.user, request_id=request_id).first()
        if existing:
            if existing.request_hash != fingerprint:
                registrar_evento(
                    evento="lote.conflicto", resultado=RegistroAuditoria.Resultado.RECHAZADO,
                    request=request, request_id=request_id, recurso="lote", recurso_id=existing.pk,
                )
                return _integration_response({
                    "request_id": request_id,
                    "status": "conflict",
                    "detail": "X-Request-ID ya fue utilizado con un lote diferente.",
                }, request_id, status_code=status.HTTP_409_CONFLICT)
            logger.info("batch_replayed request_id=%s user_id=%s", request_id, request.user.pk)
            registrar_evento(
                evento="lote.repetido", resultado=RegistroAuditoria.Resultado.EXITOSO,
                request=request, request_id=request_id, recurso="lote", recurso_id=existing.pk,
            )
            return _integration_response({
                "request_id": request_id,
                "status": "processed",
                "replayed": True,
                "batch": LotePrediccionSerializer(existing).data,
            }, request_id)

        try:
            batch = procesar_lote(
                user=request.user,
                rows=rows,
                file_name=file_name,
                first_row=first_row,
                request_id=request_id,
                request_hash=fingerprint,
            )
        except IntegrityError:
            batch = LotePrediccion.objects.filter(creado_por=request.user, request_id=request_id).first()
            if batch and batch.request_hash == fingerprint:
                return _integration_response({
                    "request_id": request_id,
                    "status": "processed",
                    "replayed": True,
                    "batch": LotePrediccionSerializer(batch).data,
                }, request_id)
            raise
        response_status = 201 if batch.estado != LotePrediccion.Estado.FALLIDO else 503
        logger.info("batch_created request_id=%s user_id=%s batch_id=%s status=%s", request_id, request.user.pk, batch.pk, batch.estado)
        registrar_evento(
            evento="lote.procesado",
            resultado=(RegistroAuditoria.Resultado.EXITOSO if response_status == 201 else RegistroAuditoria.Resultado.ERROR),
            request=request, request_id=request_id, recurso="lote", recurso_id=batch.pk,
            detalle={"estado": batch.estado, "total": batch.total_registros,
                     "exitosos": batch.registros_exitosos, "fallidos": batch.registros_fallidos},
        )
        return _integration_response({
            "request_id": request_id,
            "status": "processed" if response_status == 201 else "unavailable",
            "replayed": False,
            "batch": LotePrediccionSerializer(batch).data,
        }, request_id, status_code=response_status)
