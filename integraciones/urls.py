from django.urls import path

from .views import (
    CsvTemplateView,
    DataSchemaView,
    ExternalBatchView,
    ExternalPredictionView,
    IntegrationIndexView,
    ValidatePayloadView,
)

app_name = "integraciones"

urlpatterns = [
    path("", IntegrationIndexView.as_view(), name="index"),
    path("esquema/", DataSchemaView.as_view(), name="schema"),
    path("plantilla.csv", CsvTemplateView.as_view(), name="csv-template"),
    path("validar/", ValidatePayloadView.as_view(), name="validate"),
    path("predicciones/", ExternalPredictionView.as_view(), name="predict"),
    path("predicciones/lote/", ExternalBatchView.as_view(), name="batch"),
]
