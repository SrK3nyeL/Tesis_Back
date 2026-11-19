"""Comando Django para entrenar y registrar el mejor pipeline evaluado."""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_datetime

from ml.training import train_and_evaluate
from predicciones.models import VersionModelo


class Command(BaseCommand):
    help = (
        "Compara modelos con validacion cruzada, ajusta el umbral sin tocar la "
        "prueba independiente y almacena el artefacto ganador."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dataset",
            default=str(settings.BASE_DIR.parent / "WA_Fn-UseC_-Telco-Customer-Churn.csv"),
            help="Ruta al CSV IBM Telco Customer Churn.",
        )
        parser.add_argument(
            "--output",
            default=str(settings.CHURN_MODEL_PATH),
            help="Ruta de salida del artefacto Joblib.",
        )
        parser.add_argument(
            "--reports-dir",
            default=str(settings.BASE_DIR / "ml" / "reports"),
            help="Directorio para comparacion, metricas y predicciones de prueba.",
        )

    def handle(self, *args, **options):
        dataset_path = Path(options["dataset"]).resolve()
        output_path = Path(options["output"]).resolve()
        reports_dir = Path(options["reports_dir"]).resolve()
        if not dataset_path.is_file():
            raise CommandError(f"No se encontro el dataset: {dataset_path}")

        try:
            artifact = train_and_evaluate(
                dataset_path=dataset_path,
                artifact_path=output_path,
                reports_dir=reports_dir,
                progress=self.stdout.write,
            )
        except (ValueError, RuntimeError) as exc:
            raise CommandError(str(exc)) from exc

        trained_at = parse_datetime(artifact["trained_at"])
        VersionModelo.objects.update_or_create(
            version=artifact["version"],
            defaults={
                "nombre": artifact["name"],
                "algoritmo": artifact["algorithm"],
                "umbral": artifact["threshold"],
                "metricas": artifact["metrics"],
                "matriz_confusion": artifact["confusion_matrix"],
                "importancia_variables": artifact["feature_importances"],
                "configuracion": artifact["configuration"],
                "ruta_artefacto": str(output_path),
                "activo": True,
                "entrenado_en": trained_at,
            },
        )

        passed = sum(item["passed"] for item in artifact["kpi_results"].values())
        self.stdout.write(self.style.SUCCESS(f"Modelo seleccionado: {artifact['algorithm']}"))
        self.stdout.write(self.style.SUCCESS(f"Umbral OOF: {artifact['threshold']:.2f}"))
        self.stdout.write(self.style.SUCCESS(f"KPI cumplidos en prueba: {passed}/8"))
        self.stdout.write(self.style.SUCCESS(f"Artefacto: {output_path}"))
        self.stdout.write(self.style.SUCCESS(f"Reportes: {reports_dir}"))
