import json
import hashlib
import math
import threading
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.utils.dateparse import parse_datetime

from predicciones.models import Prediccion, VersionModelo


class ModeloNoDisponible(RuntimeError):
    pass


class ChurnModelService:
    """Carga perezosa y cacheada del artefacto; evita leerlo en cada solicitud."""

    _artifact = None
    _mtime = None
    _lock = threading.Lock()

    @classmethod
    def _normalizar_artefacto(cls, loaded, path, mtime):
        """Acepta tanto el contrato Django como el exportado por el notebook."""
        if not isinstance(loaded, dict):
            raise ModeloNoDisponible("El artefacto Joblib no contiene un diccionario compatible.")
        artifact = dict(loaded)
        pipeline = artifact.get("pipeline") or artifact.get("modelo")
        if pipeline is None or not hasattr(pipeline, "predict_proba"):
            raise ModeloNoDisponible("El artefacto no contiene un pipeline con predict_proba.")

        feature_names = artifact.get("feature_names") or artifact.get("columnas_entrada")
        if feature_names is None and hasattr(pipeline, "feature_names_in_"):
            feature_names = list(pipeline.feature_names_in_)
        if not feature_names:
            raise ModeloNoDisponible("El artefacto no declara las columnas de entrada.")

        timestamp = datetime.fromtimestamp(mtime, tz=timezone.utc)
        configuration = dict(artifact.get("configuration", artifact.get("configuracion", {})) or {})
        digest = hashlib.sha256()
        with path.open("rb") as artifact_file:
            for block in iter(lambda: artifact_file.read(1024 * 1024), b""):
                digest.update(block)
        configuration.update({
            "artifact_sha256": digest.hexdigest(),
            "artifact_size_bytes": path.stat().st_size,
            "bootstrap_intervals": artifact.get("bootstrap_intervals", {}),
            "kpi_results": artifact.get("kpi_results", {}),
            "calibration": artifact.get("calibration", {}),
        })
        artifact.update({
            "pipeline": pipeline,
            "threshold": float(artifact.get("threshold", artifact.get("umbral", 0.5))),
            "algorithm": artifact.get("algorithm") or artifact.get("nombre_modelo") or type(pipeline).__name__,
            "feature_names": list(feature_names),
            "version": artifact.get("version") or f"colab-{timestamp:%Y%m%dT%H%M%SZ}",
            "trained_at": artifact.get("trained_at") or timestamp.isoformat(),
            "name": artifact.get("name", "Modelo predictivo de abandono Telco"),
            "metrics": artifact.get("metrics", artifact.get("metricas", {})),
            "confusion_matrix": artifact.get("confusion_matrix", artifact.get("matriz_confusion", {})),
            "feature_importances": artifact.get(
                "feature_importances", artifact.get("importancia_variables", [])
            ),
            "configuration": configuration,
        })
        if not 0 < artifact["threshold"] < 1:
            raise ModeloNoDisponible("El umbral del artefacto debe estar entre 0 y 1.")
        artifact["configuration"].setdefault("artifact_source", str(path))
        return artifact

    @classmethod
    def artifact(cls):
        path = Path(settings.CHURN_MODEL_PATH)
        if not path.exists():
            raise ModeloNoDisponible("No existe un modelo entrenado. Ejecute: python manage.py entrenar_modelo")
        mtime = path.stat().st_mtime
        if cls._artifact is None or cls._mtime != mtime:
            with cls._lock:
                if cls._artifact is None or cls._mtime != mtime:
                    loaded = joblib.load(path)
                    cls._artifact = cls._normalizar_artefacto(loaded, path, mtime)
                    cls._mtime = mtime
        return cls._artifact

    @classmethod
    def version_modelo(cls):
        artifact = cls.artifact()
        trained_at = parse_datetime(artifact["trained_at"])
        # Replica la conversion que aplica JSONField (por ejemplo, claves enteras
        # pasan a texto) para no detectar cambios inexistentes en cada solicitud.
        def json_value(value):
            return json.loads(json.dumps(value, cls=DjangoJSONEncoder))

        defaults = {
            "nombre": artifact.get("name", "Modelo churn"),
            "algoritmo": artifact["algorithm"],
            "umbral": artifact["threshold"],
            "metricas": json_value(artifact["metrics"]),
            "matriz_confusion": json_value(artifact["confusion_matrix"]),
            "importancia_variables": json_value(artifact.get("feature_importances", [])),
            "configuracion": json_value(artifact.get("configuration", {})),
            "ruta_artefacto": str(settings.CHURN_MODEL_PATH),
            "activo": True,
            "entrenado_en": trained_at,
        }

        # La version del artefacto es inmutable durante la inferencia. Antes se
        # usaba update_or_create() en cada solicitud, provocando escrituras y
        # bloqueos innecesarios en SQLite incluso sin cambios reales.
        with cls._lock:
            version = VersionModelo.objects.filter(version=artifact["version"]).first()
            if version is None:
                return VersionModelo.objects.create(version=artifact["version"], **defaults)

            changed_fields = []
            for field, value in defaults.items():
                if getattr(version, field) != value:
                    setattr(version, field, value)
                    changed_fields.append(field)
            if changed_fields:
                version.save(update_fields=changed_fields)
            return version

    @classmethod
    def predecir(cls, payload):
        artifact = cls.artifact()
        started = perf_counter()
        frame = pd.DataFrame([{name: payload[name] for name in artifact["feature_names"]}])
        probability = float(artifact["pipeline"].predict_proba(frame)[0, 1])
        threshold = float(artifact["threshold"])
        if probability < settings.CHURN_LOW_RISK_MAX:
            risk = Prediccion.NivelRiesgo.BAJO
        elif probability >= settings.CHURN_HIGH_RISK_MIN:
            risk = Prediccion.NivelRiesgo.ALTO
        else:
            risk = Prediccion.NivelRiesgo.MEDIO
        return {
            "probabilidad": round(probability, 6),
            "abandono_predicho": probability >= threshold,
            "nivel_riesgo": risk,
            "explicacion": cls._explicar(frame, artifact),
            "duracion_ms": max(1, round((perf_counter() - started) * 1000)),
        }

    @staticmethod
    def _explicar(frame, artifact):
        pipeline = artifact["pipeline"]
        model = pipeline.named_steps.get("model")
        preprocess = pipeline.named_steps.get("preprocess")
        if preprocess is None or model is None or not hasattr(model, "coef_"):
            return artifact.get("feature_importances", [])[:5]
        transformed = preprocess.transform(frame)
        values = transformed.toarray()[0] if hasattr(transformed, "toarray") else np.asarray(transformed)[0]
        names = preprocess.get_feature_names_out()
        contributions = values * model.coef_[0]
        factors = []
        for index in np.argsort(np.abs(contributions))[::-1][:8]:
            value = float(contributions[index])
            if not math.isclose(value, 0.0):
                factors.append({
                    "variable": str(names[index]).replace("cat__", "").replace("num__", ""),
                    "contribucion": round(value, 5),
                    "direccion": "aumenta" if value > 0 else "reduce",
                })
        return factors
