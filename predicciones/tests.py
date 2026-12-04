from unittest.mock import patch

from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase

from .models import LotePrediccion, Prediccion, VersionModelo
from .services.model_service import ChurnModelService
from .views import safe_csv_cell
from usuarios.models import Usuario


class PrediccionAPITests(APITestCase):
    def setUp(self):
        self.user = Usuario.objects.create_user(username="predictor", email="predictor@example.com", password="pass")
        self.client.force_authenticate(self.user)
        self.payload = {
            "customerID": "TEST-001", "gender": "Female", "SeniorCitizen": 0,
            "Partner": "Yes", "Dependents": "No", "tenure": 5, "PhoneService": "Yes",
            "MultipleLines": "No", "InternetService": "Fiber optic", "OnlineSecurity": "No",
            "OnlineBackup": "No", "DeviceProtection": "No", "TechSupport": "No",
            "StreamingTV": "Yes", "StreamingMovies": "Yes", "Contract": "Month-to-month",
            "PaperlessBilling": "Yes", "PaymentMethod": "Electronic check",
            "MonthlyCharges": 95.5, "TotalCharges": 477.5,
        }

    def test_prediccion_individual_persiste_trazabilidad(self):
        response = self.client.post("/api/v1/predicciones/individual/", self.payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn(response.data["nivel_riesgo"], {"bajo", "medio", "alto"})
        self.assertGreaterEqual(response.data["probabilidad"], 0)
        self.assertIn("plan_accion", response.data)
        self.assertTrue(response.data["plan_accion"]["acciones"])
        saved = Prediccion.objects.get()
        self.assertEqual(saved.referencia_cliente, "TEST-001")
        self.assertTrue(saved.version_modelo.activo)

    def test_entrada_incompleta_no_genera_prediccion(self):
        response = self.client.post("/api/v1/predicciones/individual/", {"gender": "Female"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Prediccion.objects.count(), 0)

    def test_rechaza_combinaciones_semanticamente_incompatibles(self):
        invalid = {
            **self.payload,
            "InternetService": "No",
            "OnlineSecurity": "Yes",
            "OnlineBackup": "No internet service",
            "DeviceProtection": "No internet service",
            "TechSupport": "No internet service",
            "StreamingTV": "No internet service",
            "StreamingMovies": "No internet service",
        }
        response = self.client.post("/api/v1/predicciones/individual/", invalid, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("OnlineSecurity", response.data["detalle"])
        self.assertEqual(Prediccion.objects.count(), 0)

    def test_lote_procesa_validos_y_reporta_errores(self):
        response = self.client.post(
            "/api/v1/predicciones/lote/",
            {"registros": [self.payload, {"customerID": "INVALIDO"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["registros_exitosos"], 1)
        self.assertEqual(response.data["registros_fallidos"], 1)

    @patch("predicciones.services.prediction_service.ChurnModelService.predecir", side_effect=RuntimeError("detalle privado"))
    def test_lote_inesperado_finaliza_como_fallido(self, _mock):
        response = self.client.post(
            "/api/v1/predicciones/lote/", {"registros": [self.payload]}, format="json"
        )
        self.assertEqual(response.status_code, 503)
        batch = LotePrediccion.objects.get()
        self.assertEqual(batch.estado, LotePrediccion.Estado.FALLIDO)
        self.assertIsNotNone(batch.finalizado_en)
        self.assertNotIn("detalle privado", str(batch.errores))

    def test_consulta_filtro_exportacion_y_modelo(self):
        self.client.post("/api/v1/predicciones/individual/", self.payload, format="json")
        listing = self.client.get("/api/v1/predicciones/resultados/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 1)
        exported = self.client.get("/api/v1/predicciones/resultados/exportar/")
        self.assertEqual(exported.status_code, 200)
        self.assertIn("text/csv", exported["Content-Type"])
        model = self.client.get("/api/v1/predicciones/modelo/activo/")
        self.assertEqual(model.status_code, 200)
        self.assertIn("recall", model.data["metricas"])

    def test_exportacion_neutraliza_identificadores_con_formula(self):
        dangerous = {**self.payload, "customerID": '=HYPERLINK("https://example.com")'}
        self.client.post("/api/v1/predicciones/individual/", dangerous, format="json")
        exported = self.client.get("/api/v1/predicciones/resultados/exportar/")
        self.assertIn("'=HYPERLINK", exported.content.decode("utf-8"))
        self.assertEqual(safe_csv_cell("CLIENTE-01"), "CLIENTE-01")

    def test_analista_no_consulta_predicciones_de_otro_usuario(self):
        other = Usuario.objects.create_user(username="otro", email="otro@example.com", password="pass")
        self.client.force_authenticate(other)
        created = self.client.post("/api/v1/predicciones/individual/", self.payload, format="json")
        self.client.force_authenticate(self.user)
        listing = self.client.get("/api/v1/predicciones/resultados/")
        detail = self.client.get(f"/api/v1/predicciones/resultados/{created.data['id']}/")
        self.assertEqual(listing.data["count"], 0)
        self.assertEqual(detail.status_code, 404)

    def test_modelo_sin_cambios_no_repite_escrituras(self):
        first = ChurnModelService.version_modelo()

        with CaptureQueriesContext(connection) as queries:
            second = ChurnModelService.version_modelo()

        write_queries = [
            query["sql"] for query in queries
            if query["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
        ]
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(VersionModelo.objects.count(), 1)
        self.assertEqual(write_queries, [])

