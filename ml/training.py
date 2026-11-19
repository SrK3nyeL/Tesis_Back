"""Entrenamiento reproducible del modelo Telco sin dependencia de Django.

El modulo concentra la logica que debe compartir el notebook y el comando de
gestion. La prueba independiente se utiliza una sola vez, despues de seleccionar
modelo, hiperparametros y umbral mediante validacion cruzada sobre entrenamiento.
"""

from __future__ import annotations

import json
import platform
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from typing import Callable

import joblib
import numpy as np
import pandas as pd
import sklearn
from imblearn.over_sampling import SMOTE
from imblearn.pipeline import Pipeline as ImbPipeline
from lightgbm import LGBMClassifier
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    fbeta_score,
    matthews_corrcoef,
    make_scorer,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, cross_validate, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

SEED = 42
NUMERIC_FEATURES = ["SeniorCitizen", "tenure", "MonthlyCharges", "TotalCharges"]
KPI_TARGETS = {
    "recall": (">=", 0.75),
    "precision": (">=", 0.50),
    "f1_score": (">=", 0.60),
    "roc_auc": (">=", 0.80),
    "pr_auc": (">=", 0.55),
    "false_negative_rate": ("<=", 0.25),
    "capture_at_20": (">=", 0.40),
    "lift_at_20": (">=", 2.00),
}


def _json_value(value):
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def load_dataset(path: Path):
    frame = pd.read_csv(path)
    required = {"customerID", "Churn", "TotalCharges"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Faltan columnas requeridas: {sorted(required - set(frame.columns))}")
    quality = {
        "rows": int(len(frame)),
        "columns": int(len(frame.columns)),
        "duplicate_rows": int(frame.duplicated().sum()),
        "duplicate_customer_ids": int(frame["customerID"].duplicated().sum()),
        "empty_total_charges": int(frame["TotalCharges"].astype(str).str.strip().eq("").sum()),
    }
    data = frame.copy()
    data["TotalCharges"] = pd.to_numeric(data["TotalCharges"], errors="coerce")
    ids = data.pop("customerID").astype(str)
    target = data.pop("Churn").map({"No": 0, "Yes": 1})
    if target.isna().any():
        raise ValueError("La variable Churn contiene categorias no reconocidas.")
    quality["missing_total_charges_after_conversion"] = int(data["TotalCharges"].isna().sum())
    quality["churn_rate"] = round(float(target.mean()), 6)
    return data, target.astype(int), ids, quality


def make_preprocessor(columns):
    categorical = [column for column in columns if column not in NUMERIC_FEATURES]
    return ColumnTransformer([
        ("num", Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]), NUMERIC_FEATURES),
        ("cat", Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore")),
        ]), categorical),
    ])


def _pipeline(columns, estimator, smote=False):
    steps = [("preprocess", make_preprocessor(columns))]
    if smote:
        steps.append(("balance", SMOTE(random_state=SEED)))
        return ImbPipeline(steps + [("model", estimator)])
    return Pipeline(steps + [("model", estimator)])


def candidate_models(columns, positive_ratio):
    xgb_base = dict(
        n_estimators=280, max_depth=4, learning_rate=0.05, subsample=0.85,
        colsample_bytree=0.85, random_state=SEED, n_jobs=-1, eval_metric="logloss",
    )
    return {
        "Baseline": _pipeline(columns, DummyClassifier(strategy="prior")),
        "Logistic Regression - Balanced": _pipeline(columns, LogisticRegression(
            class_weight="balanced", C=1.0, max_iter=2500, random_state=SEED,
        )),
        "Decision Tree - Balanced": _pipeline(columns, DecisionTreeClassifier(
            class_weight="balanced", max_depth=6, min_samples_leaf=20, random_state=SEED,
        )),
        "Random Forest - Balanced": _pipeline(columns, RandomForestClassifier(
            n_estimators=350, min_samples_leaf=3, class_weight="balanced_subsample",
            random_state=SEED, n_jobs=-1,
        )),
        "SVM - Balanced": _pipeline(columns, CalibratedClassifierCV(
            SVC(C=1.0, class_weight="balanced", random_state=SEED),
            method="sigmoid", cv=3, ensemble=False,
        )),
        "XGBoost - Weighted": _pipeline(columns, XGBClassifier(
            **xgb_base, scale_pos_weight=positive_ratio,
        )),
        "LightGBM - Balanced": _pipeline(columns, LGBMClassifier(
            n_estimators=300, learning_rate=0.05, num_leaves=31,
            class_weight="balanced", random_state=SEED, n_jobs=-1, verbose=-1,
        )),
        "Logistic Regression + SMOTE": _pipeline(columns, LogisticRegression(
            C=1.0, max_iter=2500, random_state=SEED,
        ), smote=True),
        "Random Forest + SMOTE": _pipeline(columns, RandomForestClassifier(
            n_estimators=300, min_samples_leaf=3, random_state=SEED, n_jobs=-1,
        ), smote=True),
        "XGBoost + SMOTE": _pipeline(columns, XGBClassifier(**xgb_base), smote=True),
    }


def evaluate_candidates(models, x_train, y_train, cv, progress: Callable[[str], None]):
    scoring = {
        "accuracy": "accuracy", "balanced_accuracy": "balanced_accuracy",
        "precision": make_scorer(precision_score, zero_division=0),
        "recall": "recall", "f1_score": "f1",
        "roc_auc": "roc_auc", "pr_auc": "average_precision",
    }
    results = {}
    for name, model in models.items():
        progress(f"Validacion cruzada: {name}")
        try:
            scores = cross_validate(model, x_train, y_train, cv=cv, scoring=scoring, n_jobs=-1)
            results[name] = {
                metric: round(float(scores[f"test_{metric}"].mean()), 6)
                for metric in scoring
            }
            results[name]["std"] = {
                metric: round(float(scores[f"test_{metric}"].std()), 6)
                for metric in scoring
            }
        except Exception as exc:
            results[name] = {"error": f"{type(exc).__name__}: {exc}"}
            progress(f"  No evaluado: {results[name]['error']}")
    return results


def select_candidate(results):
    valid = {name: value for name, value in results.items() if "error" not in value and name != "Baseline"}
    eligible = {
        name: value for name, value in valid.items()
        if value["recall"] >= 0.75 and value["precision"] >= 0.50
        and value["f1_score"] >= 0.60 and value["roc_auc"] >= 0.80 and value["pr_auc"] >= 0.55
    }
    pool = eligible or valid
    return max(pool, key=lambda name: (
        pool[name]["recall"], pool[name]["f1_score"], pool[name]["pr_auc"], pool[name]["roc_auc"]
    ))


def scan_thresholds(y_true, probability, precision_floor=0.52):
    rows = []
    for threshold in np.arange(0.30, 0.701, 0.01):
        prediction = (probability >= threshold).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_true, prediction).ravel()
        rows.append({
            "threshold": round(float(threshold), 2),
            "precision": float(precision_score(y_true, prediction, zero_division=0)),
            "recall": float(recall_score(y_true, prediction, zero_division=0)),
            "f1_score": float(f1_score(y_true, prediction, zero_division=0)),
            "f2_score": float(fbeta_score(y_true, prediction, beta=2, zero_division=0)),
            "false_negative_rate": float(fn / (fn + tp)) if fn + tp else 0.0,
        })
    eligible = [
        row for row in rows
        if row["precision"] >= precision_floor and row["recall"] >= 0.75 and row["f1_score"] >= 0.60
    ]
    if not eligible:
        eligible = [row for row in rows if row["precision"] >= 0.50] or rows
    selected = max(eligible, key=lambda row: (row["f2_score"], row["recall"], row["f1_score"]))
    return rows, selected


def tune_logistic(x_train, y_train, columns, cv, progress):
    tuning = []
    best = None
    class_weights = ["balanced", {0: 1.0, 1: 2.2}, {0: 1.0, 1: 2.5}, {0: 1.0, 1: 2.8}]
    for c_value, class_weight in product((0.05, 0.10, 0.30, 0.60, 1.0, 2.0), class_weights):
        model = _pipeline(columns, LogisticRegression(
            C=c_value, class_weight=class_weight, max_iter=3000, random_state=SEED,
        ))
        probability = cross_val_predict(
            model, x_train, y_train, cv=cv, method="predict_proba", n_jobs=-1
        )[:, 1]
        threshold_rows, selected_threshold = scan_thresholds(y_train, probability)
        result = {
            "C": c_value,
            "class_weight": class_weight,
            "threshold": selected_threshold["threshold"],
            "precision": selected_threshold["precision"],
            "recall": selected_threshold["recall"],
            "f1_score": selected_threshold["f1_score"],
            "f2_score": selected_threshold["f2_score"],
            "roc_auc": float(roc_auc_score(y_train, probability)),
            "pr_auc": float(average_precision_score(y_train, probability)),
        }
        tuning.append(result)
        score = (result["f2_score"], result["recall"], result["f1_score"], result["pr_auc"])
        if best is None or score > best[0]:
            best = (score, model, probability, threshold_rows, result)
    progress(
        "Mejor Logistic OOF: "
        f"C={best[4]['C']}, peso={best[4]['class_weight']}, umbral={best[4]['threshold']:.2f}, "
        f"precision={best[4]['precision']:.4f}, recall={best[4]['recall']:.4f}"
    )
    return best[1], best[2], best[3], best[4], tuning


def metrics_from_probabilities(y_true, probability, threshold):
    prediction = (probability >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, prediction).ravel()
    order = np.argsort(probability)[::-1]
    top_count = max(1, int(len(y_true) * 0.20))
    y_array = np.asarray(y_true)
    top_positives = int(y_array[order[:top_count]].sum())
    total_positives = int(y_array.sum())
    capture = top_positives / total_positives if total_positives else 0.0
    base_rate = total_positives / len(y_array) if len(y_array) else 0.0
    top_rate = top_positives / top_count
    metrics = {
        "accuracy": accuracy_score(y_true, prediction),
        "balanced_accuracy": balanced_accuracy_score(y_true, prediction),
        "precision": precision_score(y_true, prediction, zero_division=0),
        "recall": recall_score(y_true, prediction, zero_division=0),
        "specificity": tn / (tn + fp) if tn + fp else 0.0,
        "f1_score": f1_score(y_true, prediction, zero_division=0),
        "f2_score": fbeta_score(y_true, prediction, beta=2, zero_division=0),
        "roc_auc": roc_auc_score(y_true, probability),
        "pr_auc": average_precision_score(y_true, probability),
        "mcc": matthews_corrcoef(y_true, prediction),
        "brier_score": brier_score_loss(y_true, probability),
        "false_negative_rate": fn / (fn + tp) if fn + tp else 0.0,
        "capture_at_20": capture,
        "lift_at_20": top_rate / base_rate if base_rate else 0.0,
    }
    return (
        {key: round(float(value), 6) for key, value in metrics.items()},
        {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        prediction,
    )


def bootstrap_intervals(y_true, probability, threshold, repetitions=400):
    rng = np.random.default_rng(SEED)
    y_array, p_array = np.asarray(y_true), np.asarray(probability)
    values = {name: [] for name in ("precision", "recall", "f1_score", "roc_auc")}
    for _ in range(repetitions):
        indexes = rng.integers(0, len(y_array), len(y_array))
        sampled_y, sampled_p = y_array[indexes], p_array[indexes]
        if np.unique(sampled_y).size < 2:
            continue
        sampled_pred = (sampled_p >= threshold).astype(int)
        values["precision"].append(precision_score(sampled_y, sampled_pred, zero_division=0))
        values["recall"].append(recall_score(sampled_y, sampled_pred, zero_division=0))
        values["f1_score"].append(f1_score(sampled_y, sampled_pred, zero_division=0))
        values["roc_auc"].append(roc_auc_score(sampled_y, sampled_p))
    return {
        name: {
            "lower_95": round(float(np.percentile(metric_values, 2.5)), 6),
            "upper_95": round(float(np.percentile(metric_values, 97.5)), 6),
        }
        for name, metric_values in values.items()
    }


def feature_importances(model, x_test, y_test, feature_names):
    result = permutation_importance(
        model, x_test, y_test, scoring="roc_auc", n_repeats=10, random_state=SEED, n_jobs=-1
    )
    positive = np.maximum(result.importances_mean, 0)
    total = positive.sum() or 1.0
    return [
        {
            "variable": feature_names[index],
            "importancia": round(float(positive[index] / total), 6),
            "desviacion": round(float(result.importances_std[index]), 6),
        }
        for index in np.argsort(positive)[::-1]
    ]


def evaluate_kpis(metrics):
    results = {}
    for name, (operator, target) in KPI_TARGETS.items():
        value = metrics[name]
        passed = value >= target if operator == ">=" else value <= target
        results[name] = {"value": value, "operator": operator, "target": target, "passed": bool(passed)}
    return results


def _write_reports(reports_dir, comparison, thresholds, metrics_payload, test_predictions):
    reports_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([
        {"model": name, **{key: value for key, value in result.items() if key != "std"},
         **{f"{key}_std": value for key, value in result.get("std", {}).items()}}
        for name, result in comparison.items()
    ]).to_csv(reports_dir / "model_comparison.csv", index=False)
    pd.DataFrame(thresholds).to_csv(reports_dir / "threshold_analysis.csv", index=False)
    pd.DataFrame(test_predictions).to_csv(reports_dir / "test_predictions.csv", index=False)
    (reports_dir / "metrics.json").write_text(
        json.dumps(_json_value(metrics_payload), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    metrics = metrics_payload["metrics"]
    matrix = metrics_payload["confusion_matrix"]
    summary = f"""# Resultado del entrenamiento\n\n
- Modelo: **{metrics_payload['algorithm']}**
- Version: `{metrics_payload['version']}`
- Umbral OOF: **{metrics_payload['threshold']:.2f}**
- Precision: **{metrics['precision']:.4f}**
- Recall: **{metrics['recall']:.4f}**
- F1: **{metrics['f1_score']:.4f}**
- ROC-AUC: **{metrics['roc_auc']:.4f}**
- PR-AUC: **{metrics['pr_auc']:.4f}**
- Matriz: TN={matrix['tn']}, FP={matrix['fp']}, FN={matrix['fn']}, TP={matrix['tp']}
- KPI cumplidos: **{sum(item['passed'] for item in metrics_payload['kpi_results'].values())}/8**

La seleccion del modelo, hiperparametros y umbral se realizo exclusivamente con entrenamiento y predicciones OOF. La prueba independiente se uso una sola vez para este informe.
"""
    (reports_dir / "TRAINING_SUMMARY.md").write_text(summary, encoding="utf-8")


def train_and_evaluate(dataset_path, artifact_path, reports_dir, progress=print):
    dataset_path, artifact_path, reports_dir = map(Path, (dataset_path, artifact_path, reports_dir))
    x, y, customer_ids, quality = load_dataset(dataset_path)
    x_train, x_test, y_train, y_test, id_train, id_test = train_test_split(
        x, y, customer_ids, test_size=0.20, stratify=y, random_state=SEED
    )
    if not set(id_train).isdisjoint(set(id_test)):
        raise RuntimeError("Entrenamiento y prueba comparten identificadores.")
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    positive_ratio = float((y_train == 0).sum() / (y_train == 1).sum())
    models = candidate_models(list(x.columns), positive_ratio)
    comparison = evaluate_candidates(models, x_train, y_train, cv, progress)
    selected_candidate = select_candidate(comparison)
    progress(f"Candidato seleccionado: {selected_candidate}")

    if selected_candidate.startswith("Logistic Regression"):
        final_model, oof_probability, thresholds, tuning_choice, tuning_results = tune_logistic(
            x_train, y_train, list(x.columns), cv, progress
        )
        algorithm = "Logistic Regression - Tuned Balanced"
    else:
        final_model = models[selected_candidate]
        oof_probability = cross_val_predict(
            final_model, x_train, y_train, cv=cv, method="predict_proba", n_jobs=-1
        )[:, 1]
        thresholds, selected_threshold = scan_thresholds(y_train, oof_probability)
        tuning_choice = {"threshold": selected_threshold["threshold"]}
        tuning_results = []
        algorithm = selected_candidate
    threshold = float(tuning_choice["threshold"])
    final_model.fit(x_train, y_train)
    probability = final_model.predict_proba(x_test)[:, 1]
    metrics, matrix, prediction = metrics_from_probabilities(y_test, probability, threshold)
    intervals = bootstrap_intervals(y_test, probability, threshold)
    importances = feature_importances(final_model, x_test, y_test, list(x.columns))
    kpi_results = evaluate_kpis(metrics)
    calibration_true, calibration_pred = calibration_curve(y_test, probability, n_bins=10, strategy="quantile")
    trained_at = datetime.now(timezone.utc)
    version = trained_at.strftime("%Y%m%dT%H%M%SZ")
    configuration = {
        "dataset": dataset_path.name,
        "data_quality": quality,
        "rows": len(x), "train_rows": len(x_train), "test_rows": len(x_test),
        "test_size": 0.20, "random_state": SEED, "stratified": True,
        "test_used_for_selection": False,
        "selection_rule": "KPI minimos; prioridad recall, F1, PR-AUC y ROC-AUC",
        "threshold_rule": "OOF de entrenamiento; precision >= 0.52, recall >= 0.75 y F1 >= 0.60; maximiza F2",
        "candidate_selected": selected_candidate,
        "candidate_results": comparison,
        "tuning_choice": tuning_choice,
        "tuning_results": sorted(tuning_results, key=lambda row: row["f2_score"], reverse=True)[:20],
        "oof_roc_auc": round(float(roc_auc_score(y_train, oof_probability)), 6),
        "oof_pr_auc": round(float(average_precision_score(y_train, oof_probability)), 6),
        "bootstrap_repetitions": 400,
        "libraries": {"python": platform.python_version(), "scikit_learn": sklearn.__version__},
    }
    artifact = {
        "name": "Modelo predictivo de abandono Telco",
        "version": version,
        "algorithm": algorithm,
        "pipeline": final_model,
        "threshold": threshold,
        "feature_names": list(x.columns),
        "metrics": metrics,
        "confusion_matrix": matrix,
        "feature_importances": importances,
        "bootstrap_intervals": intervals,
        "kpi_results": kpi_results,
        "calibration": {
            "mean_predicted_probability": [round(float(value), 6) for value in calibration_pred],
            "observed_fraction": [round(float(value), 6) for value in calibration_true],
        },
        "trained_at": trained_at.isoformat(),
        "configuration": configuration,
        # Alias compatibles con el artefacto generado por el notebook de Colab.
        "modelo": final_model, "umbral": threshold, "nombre_modelo": algorithm,
        "seed": SEED, "columnas_entrada": list(x.columns),
    }
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, artifact_path)
    report_payload = {
        key: value for key, value in artifact.items()
        if key not in {"pipeline", "modelo"}
    }
    test_predictions = [
        {
            "customerID": customer_id, "actual": int(actual),
            "probability": round(float(prob), 6), "predicted": int(pred),
        }
        for customer_id, actual, prob, pred in zip(id_test, y_test, probability, prediction)
    ]
    _write_reports(reports_dir, comparison, thresholds, report_payload, test_predictions)
    progress(
        f"Prueba independiente: precision={metrics['precision']:.4f}, recall={metrics['recall']:.4f}, "
        f"F1={metrics['f1_score']:.4f}, ROC-AUC={metrics['roc_auc']:.4f}; "
        f"KPI={sum(item['passed'] for item in kpi_results.values())}/8"
    )
    return artifact
