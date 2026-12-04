import csv
import io
from datetime import timedelta

from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APITestCase

from predicciones.models import LotePrediccion, Prediccion
from usuarios.models import Usuario

from .models import CredencialAPI, RegistroAuditoria
from .schema import CSV_COLUMNS, EXAMPLE_PAYLOAD


class IntegrationAPITests(APITestCase):
    def setUp(self):
        self.user = Usuario.objects.create_user(
            username="integrador", email="integrador@example.com", password="ClaveAPI123!"
        )

    def test_indice_esquema_y_plantilla_son_autodescriptivos(self):
        index = self.client.get("/api/v1/integracion/")
        schema = self.client.get("/api/v1/integracion/esquema/")
        template = self.client.get("/api/v1/integracion/plantilla.csv")

        self.assertEqual(index.status_code, 200)
        self.assertEqual(index.data["authentication"]["types"], ["Token", "ApiKey"])
        self.assertEqual(schema.status_code, 200)
        self.assertEqual(schema.data["field_count"], 20)
        self.assertEqual(len([item for item in schema.data["fields"] if item["required"]]), 19)
        self.assertEqual(template.status_code, 200)
        rows = list(csv.DictReader(io.StringIO(template.content.decode("utf-8-sig"))))
        self.assertEqual(list(rows[0]), CSV_COLUMNS)
        self.assertEqual(rows[0]["customerID"], EXAMPLE_PAYLOAD["customerID"])

    def test_openapi_swagger_y_redoc_estan_disponibles(self):
        api_root = self.client.get("/api/v1/")
        schema = self.client.get("/api/schema/")
        swagger = self.client.get("/api/docs/")
        redoc = self.client.get("/api/redoc/")
        self.assertEqual(api_root.status_code, 200)
        self.assertEqual(api_root.data["version"], "1.2.0")
        self.assertTrue(api_root.data["swagger"].endswith("/api/docs/"))
        self.assertEqual(schema.status_code, 200)
        self.assertIn("application/vnd.oai.openapi", schema["Content-Type"])
        self.assertContains(swagger, 'id="swagger-ui"')
        self.assertContains(redoc, "redoc")

    def test_csv_rechaza_columnas_no_documentadas(self):
        self.client.force_authenticate(self.user)
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS + ["campo_secreto"])
        writer.writeheader()
        writer.writerow({**EXAMPLE_PAYLOAD, "campo_secreto": "no debe ignorarse"})
        uploaded = SimpleUploadedFile("clientes.csv", stream.getvalue().encode("utf-8"), "text/csv")
        response = self.client.post(
            "/api/v1/integracion/predicciones/lote/", {"archivo": uploaded}, format="multipart"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["unexpected_columns"], ["campo_secreto"])

    def test_operaciones_externas_requieren_token(self):
        for path in (
            "/api/v1/integracion/validar/",
            "/api/v1/integracion/predicciones/",
            "/api/v1/integracion/predicciones/lote/",
        ):
            with self.subTest(path=path):
                response = self.client.post(path, EXAMPLE_PAYLOAD, format="json")
                self.assertEqual(response.status_code, 401)

    def test_validacion_no_persiste_prediccion(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/v1/integracion/validar/", EXAMPLE_PAYLOAD, format="json",
            HTTP_X_REQUEST_ID="CRM-VALIDACION-001",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["valid"])
        self.assertEqual(response.data["request_id"], "CRM-VALIDACION-001")
        self.assertEqual(response["X-Request-ID"], "CRM-VALIDACION-001")
        self.assertEqual(Prediccion.objects.count(), 0)

    def test_error_de_validacion_conserva_id_de_correlacion(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/v1/integracion/validar/", {"gender": "Female"}, format="json",
            HTTP_X_REQUEST_ID="CRM-ERROR-001",
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.data["error"])
        self.assertEqual(response.data["request_id"], "CRM-ERROR-001")
        self.assertEqual(response["X-Request-ID"], "CRM-ERROR-001")

    def test_prediccion_externa_devuelve_contrato_trazable(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/v1/integracion/predicciones/", EXAMPLE_PAYLOAD, format="json",
            HTTP_X_REQUEST_ID="ERP-0001",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "processed")
        self.assertEqual(response.data["request_id"], "ERP-0001")
        self.assertEqual(response["X-API-Version"], "1.0")
        self.assertIn("probabilidad", response.data["result"])
        self.assertIn("version_modelo", response.data["result"])
        self.assertIn("plan_accion", response.data["result"])
        self.assertTrue(response.data["result"]["plan_accion"]["acciones"])
        self.assertEqual(Prediccion.objects.get().referencia_cliente, "EXT-0001")
        audit = RegistroAuditoria.objects.get(evento="prediccion.creada")
        self.assertEqual(audit.request_id, "ERP-0001")
        self.assertNotIn("MonthlyCharges", str(audit.detalle))
        self.assertNotIn("token", str(audit.detalle).lower())

    def test_request_id_hace_prediccion_idempotente_y_detecta_conflicto(self):
        self.client.force_authenticate(self.user)
        first = self.client.post(
            "/api/v1/integracion/predicciones/", EXAMPLE_PAYLOAD, format="json",
            HTTP_X_REQUEST_ID="ERP-IDEMPOTENTE-01",
        )
        replay = self.client.post(
            "/api/v1/integracion/predicciones/", EXAMPLE_PAYLOAD, format="json",
            HTTP_X_REQUEST_ID="ERP-IDEMPOTENTE-01",
        )
        changed = {**EXAMPLE_PAYLOAD, "tenure": 20}
        conflict = self.client.post(
            "/api/v1/integracion/predicciones/", changed, format="json",
            HTTP_X_REQUEST_ID="ERP-IDEMPOTENTE-01",
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.data["replayed"])
        self.assertEqual(first.data["result"]["id"], replay.data["result"]["id"])
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(Prediccion.objects.filter(request_id="ERP-IDEMPOTENTE-01").count(), 1)

    def test_api_key_respeta_expiracion_y_alcances(self):
        credential, raw_key = CredencialAPI.generar(
            usuario=self.user, nombre="CRM pruebas", alcances=["validate"],
            expira_en=timezone.now() + timedelta(days=1),
        )
        self.client.force_authenticate(user=None)
        self.client.credentials(HTTP_AUTHORIZATION=f"ApiKey {raw_key}")
        validation = self.client.post("/api/v1/integracion/validar/", EXAMPLE_PAYLOAD, format="json")
        prediction = self.client.post("/api/v1/integracion/predicciones/", EXAMPLE_PAYLOAD, format="json")
        self.assertEqual(validation.status_code, 200, validation.data)
        self.assertEqual(prediction.status_code, 403)

        credential.expira_en = timezone.now() - timedelta(seconds=1)
        credential.save(update_fields=["expira_en"])
        expired = self.client.post("/api/v1/integracion/validar/", EXAMPLE_PAYLOAD, format="json")
        self.assertEqual(expired.status_code, 401)

    def test_lote_externo_conserva_exitos_y_errores(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            "/api/v1/integracion/predicciones/lote/",
            {"registros": [EXAMPLE_PAYLOAD, {"customerID": "INVALIDO"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["batch"]["total_registros"], 2)
        self.assertEqual(response.data["batch"]["registros_exitosos"], 1)
        self.assertEqual(response.data["batch"]["registros_fallidos"], 1)

    def test_request_id_hace_lote_idempotente(self):
        self.client.force_authenticate(self.user)
        payload = {"registros": [EXAMPLE_PAYLOAD]}
        first = self.client.post(
            "/api/v1/integracion/predicciones/lote/", payload, format="json",
            HTTP_X_REQUEST_ID="LOTE-IDEMPOTENTE-01",
        )
        replay = self.client.post(
            "/api/v1/integracion/predicciones/lote/", payload, format="json",
            HTTP_X_REQUEST_ID="LOTE-IDEMPOTENTE-01",
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.data["replayed"])
        self.assertEqual(LotePrediccion.objects.filter(request_id="LOTE-IDEMPOTENTE-01").count(), 1)
