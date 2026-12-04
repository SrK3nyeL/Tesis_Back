import csv
import io

from django.conf import settings
from django.http import HttpResponse
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema

from .models import LotePrediccion, Prediccion, VersionModelo
from .serializers import (
    LotePrediccionSerializer,
    PrediccionEntradaSerializer,
    PrediccionSerializer,
    VersionModeloSerializer,
)
from .services.model_service import ChurnModelService, ModeloNoDisponible
from .services.prediction_service import guardar_prediccion, procesar_lote
from integraciones.schema import CSV_COLUMNS, csv_header_errors
from usuarios.permissions import puede_ver_global


def safe_csv_cell(value):
    """Evita que una referencia externa sea interpretada como fórmula por Excel."""
    text = str(value)
    return f"'{text}" if text.lstrip().startswith(("=", "+", "-", "@")) else text


class PrediccionIndividualView(APIView):
    @extend_schema(tags=["Predicciones"], request=PrediccionEntradaSerializer, responses=PrediccionSerializer)
    def post(self, request):
        serializer = PrediccionEntradaSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        try:
            prediction = guardar_prediccion(user=request.user, validated_data=serializer.validated_data)
        except ModeloNoDisponible as exc:
            return Response({"detalle": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(PrediccionSerializer(prediction).data, status=status.HTTP_201_CREATED)


class PrediccionLoteView(APIView):
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    @extend_schema(tags=["Predicciones"], request=OpenApiTypes.OBJECT, responses=LotePrediccionSerializer)
    def post(self, request):
        uploaded = request.FILES.get("archivo")
        if uploaded:
            if not uploaded.name.lower().endswith(".csv"):
                return Response({"detalle": "El archivo debe tener extension CSV."}, status=400)
            if uploaded.size > settings.CHURN_MAX_UPLOAD_BYTES:
                return Response({"detalle": "El archivo supera el tamaño maximo permitido."}, status=400)
            try:
                content = uploaded.read().decode("utf-8-sig")
            except UnicodeDecodeError:
                return Response({"detalle": "El CSV debe estar codificado en UTF-8."}, status=400)
            reader = csv.DictReader(io.StringIO(content))
            header_errors = csv_header_errors(reader.fieldnames)
            if header_errors["missing"] or header_errors["unexpected"]:
                return Response({
                    "detalle": "La cabecera no coincide con el contrato CSV.",
                    "columnas_faltantes": header_errors["missing"],
                    "columnas_desconocidas": header_errors["unexpected"],
                }, status=400)
            rows = list(reader)
            file_name = uploaded.name
        else:
            rows = request.data.get("registros", [])
            file_name = "solicitud-json"
        if not isinstance(rows, list) or not rows:
            return Response({"detalle": "Envie un archivo CSV o una lista no vacia en 'registros'."}, status=400)
        if len(rows) > settings.CHURN_MAX_BATCH_ROWS:
            return Response({"detalle": f"El lote supera el maximo de {settings.CHURN_MAX_BATCH_ROWS} filas."}, status=400)

        batch = procesar_lote(
            user=request.user,
            rows=rows,
            file_name=file_name,
            first_row=2 if uploaded else 1,
        )
        response_status = 201 if batch.estado != LotePrediccion.Estado.FALLIDO else 503
        return Response(LotePrediccionSerializer(batch).data, status=response_status)


class PrediccionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Prediccion.objects.all()
    serializer_class = PrediccionSerializer
    lookup_value_converter = "int"

    def get_queryset(self):
        queryset = Prediccion.objects.select_related("cliente", "version_modelo", "creado_por")
        if not puede_ver_global(self.request.user):
            queryset = queryset.filter(creado_por=self.request.user)
        if risk := self.request.query_params.get("riesgo"):
            queryset = queryset.filter(nivel_riesgo=risk)
        if churn := self.request.query_params.get("abandono"):
            queryset = queryset.filter(abandono_predicho=churn.lower() in {"1", "true", "si"})
        if batch := self.request.query_params.get("lote"):
            queryset = queryset.filter(lote_id=batch)
        if reference := self.request.query_params.get("cliente"):
            queryset = queryset.filter(referencia_cliente__icontains=reference)
        return queryset

    @action(detail=True, methods=["get"])
    def explicacion(self, request, pk=None):
        prediction = self.get_object()
        return Response({
            "prediccion_id": prediction.id,
            "version_modelo": prediction.version_modelo.version,
            "probabilidad": prediction.probabilidad,
            "factores": prediction.explicacion,
            "plan_accion": prediction.plan_accion,
        })

    @action(detail=False, methods=["get"])
    def exportar(self, request):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="predicciones_churn.csv"'
        writer = csv.writer(response)
        writer.writerow(["id", "cliente", "abandono_predicho", "probabilidad", "nivel_riesgo", "modelo", "fecha"])
        for item in self.filter_queryset(self.get_queryset()).iterator():
            writer.writerow([
                item.id, safe_csv_cell(item.referencia_cliente), item.abandono_predicho, item.probabilidad,
                item.nivel_riesgo, item.version_modelo.version, item.creado_en.isoformat(),
            ])
        return response


class LotePrediccionListView(generics.ListAPIView):
    serializer_class = LotePrediccionSerializer

    def get_queryset(self):
        queryset = LotePrediccion.objects.select_related("creado_por")
        if not puede_ver_global(self.request.user):
            queryset = queryset.filter(creado_por=self.request.user)
        return queryset


class ModeloActivoView(APIView):
    @extend_schema(tags=["Predicciones"], responses=VersionModeloSerializer)
    def get(self, request):
        try:
            model = ChurnModelService.version_modelo()
        except ModeloNoDisponible as exc:
            return Response({"detalle": str(exc)}, status=503)
        return Response(VersionModeloSerializer(model).data)


class HistorialModelosView(generics.ListAPIView):
    queryset = VersionModelo.objects.all()
    serializer_class = VersionModeloSerializer
