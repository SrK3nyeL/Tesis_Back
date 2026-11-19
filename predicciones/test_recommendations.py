from django.test import SimpleTestCase

from .models import Prediccion
from .services.recommendation_service import generar_plan_accion


class RecommendationServiceTests(SimpleTestCase):
    def setUp(self):
        self.high_risk_payload = {
            "SeniorCitizen": 0,
            "tenure": 3,
            "InternetService": "Fiber optic",
            "OnlineSecurity": "No",
            "OnlineBackup": "No",
            "DeviceProtection": "No",
            "TechSupport": "No",
            "Contract": "Month-to-month",
            "PaymentMethod": "Electronic check",
            "MonthlyCharges": 95.50,
        }

    def test_riesgo_alto_prioriza_contacto_y_acciones_segun_datos(self):
        plan = generar_plan_accion(self.high_risk_payload, Prediccion.NivelRiesgo.ALTO)
        codes = {item["codigo"] for item in plan["acciones"]}

        self.assertEqual(plan["prioridad"], "urgente")
        self.assertIn("24 horas", plan["plazo"])
        self.assertIn("contacto_retencion", codes)
        self.assertIn("contrato", codes)
        self.assertIn("onboarding", codes)
        self.assertLessEqual(len(plan["acciones"]), 5)

    def test_riesgo_medio_genera_seguimiento_preventivo(self):
        plan = generar_plan_accion(
            {**self.high_risk_payload, "tenure": 18, "Contract": "One year"},
            Prediccion.NivelRiesgo.MEDIO,
        )

        self.assertEqual(plan["prioridad"], "preventiva")
        self.assertIn("7 dias", plan["plazo"])
        self.assertTrue(plan["acciones"])
        self.assertIn("No prueban causalidad", plan["nota"])
