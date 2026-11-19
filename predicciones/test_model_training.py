"""Pruebas unitarias del entrenamiento y del contrato de artefactos ML."""

from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
from django.conf import settings
from django.test import SimpleTestCase, override_settings

from ml.training import metrics_from_probabilities, scan_thresholds, select_candidate
from predicciones.services.model_service import ChurnModelService, ModeloNoDisponible


class TrainingSelectionTests(SimpleTestCase):
    def test_umbral_se_selecciona_solo_con_metricas_de_validacion(self):
        y_true = np.array([0, 0, 0, 0, 1, 1, 1, 1])
        probabilities = np.array([0.05, 0.15, 0.35, 0.55, 0.45, 0.65, 0.80, 0.95])
        rows, selected = scan_thresholds(y_true, probabilities, precision_floor=0.50)

        self.assertGreater(len(rows), 30)
        self.assertGreaterEqual(selected["precision"], 0.50)
        self.assertGreaterEqual(selected["recall"], 0.75)
        self.assertGreaterEqual(selected["f1_score"], 0.60)

    def test_seleccion_prioriza_recall_entre_candidatos_que_cumplen_kpi(self):
        candidates = {
            "Baseline": {"recall": 0.0, "precision": 0.0, "f1_score": 0.0, "roc_auc": 0.5, "pr_auc": 0.25},
            "Modelo A": {"recall": 0.79, "precision": 0.52, "f1_score": 0.63, "roc_auc": 0.84, "pr_auc": 0.64},
            "Modelo B": {"recall": 0.76, "precision": 0.60, "f1_score": 0.67, "roc_auc": 0.86, "pr_auc": 0.66},
        }
        self.assertEqual(select_candidate(candidates), "Modelo A")

    def test_metricas_y_matriz_se_calculan_con_el_umbral_declarado(self):
        y_true = np.array([0, 0, 1, 1])
        probabilities = np.array([0.10, 0.60, 0.55, 0.90])
        metrics, matrix, prediction = metrics_from_probabilities(y_true, probabilities, 0.50)

        self.assertEqual(matrix, {"tn": 1, "fp": 1, "fn": 0, "tp": 2})
        self.assertEqual(prediction.tolist(), [0, 1, 1, 1])
        self.assertEqual(metrics["recall"], 1.0)
        self.assertEqual(metrics["precision"], round(2 / 3, 6))


class ArtifactCompatibilityTests(SimpleTestCase):
    def tearDown(self):
        ChurnModelService._artifact = None
        ChurnModelService._mtime = None

    def test_carga_artefacto_con_nombres_exportados_por_colab(self):
        current = joblib.load(settings.CHURN_MODEL_PATH)
        colab_artifact = {
            "modelo": current["pipeline"],
            "umbral": current["threshold"],
            "nombre_modelo": current["algorithm"],
            "columnas_entrada": current["feature_names"],
            "seed": 42,
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / "modelo_churn.joblib"
            joblib.dump(colab_artifact, path)
            ChurnModelService._artifact = None
            ChurnModelService._mtime = None
            with override_settings(CHURN_MODEL_PATH=path):
                normalized = ChurnModelService.artifact()

        self.assertIs(normalized["pipeline"], normalized["modelo"])
        self.assertEqual(normalized["threshold"], colab_artifact["umbral"])
        self.assertEqual(normalized["algorithm"], colab_artifact["nombre_modelo"])
        self.assertEqual(normalized["feature_names"], colab_artifact["columnas_entrada"])
        self.assertTrue(normalized["version"].startswith("colab-"))

    def test_rechaza_artefacto_sin_pipeline_predictivo(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "invalido.joblib"
            joblib.dump({"umbral": 0.5}, path)
            ChurnModelService._artifact = None
            ChurnModelService._mtime = None
            with override_settings(CHURN_MODEL_PATH=path):
                with self.assertRaises(ModeloNoDisponible):
                    ChurnModelService.artifact()
