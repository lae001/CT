"""Модуль для тестирования модели на полном внешнем датасете (все аксиальные CT)."""

import os
import json
import time
from typing import List, Dict, Any
import pandas as pd

from .api_client import LungScanClient
from .config import (
    EXTERNAL_MARKUP_PATH,
    EXTERNAL_RESULTS_PATH,
)


def run_external_inference_tests(
    client: LungScanClient = None,
    markup_path: str = EXTERNAL_MARKUP_PATH,
) -> List[Dict[str, Any]]:
    """
    Прогоняет весь внешний датасет (все аксиальные CT) через API.
    Для каждого исследования создаётся временный ZIP с декомпрессированными DICOM,
    т.к. API не поддерживает сжатые DICOM (JPEG Lossless).
    
    Returns:
        Список результатов по каждому исследованию с полями:
        dataset, study_id, gt, pred, prob, status, elapsed, raw.
    """
    import shutil
    from .dataset_builder import build_temp_decompressed_zip
    from .config import BASE_DIR

    client = client or LungScanClient()
    markup = pd.read_excel(markup_path)
    results = []

    total = len(markup)
    for idx, row in markup.iterrows():
        dataset = row.get("dataset", "unknown")
        study_id = row["study_id"]
        gt = int(row["label"])
        study_path = os.path.join(BASE_DIR, dataset, study_id)

        if not os.path.isdir(study_path):
            print(f"[{idx+1}/{total}] [SKIP] Study dir not found: {study_path}")
            continue

        # Создаём временный ZIP с декомпрессией
        print(f"[{idx+1}/{total}] [PACK] {dataset}/{study_id} ...")
        zip_start = time.time()
        try:
            zip_path = build_temp_decompressed_zip(study_path)
        except Exception as e:
            print(f"[{idx+1}/{total}] [SKIP] Failed to build ZIP: {e}")
            continue
        zip_elapsed = time.time() - zip_start

        # Инференс
        start = time.time()
        try:
            res = client.predict(zip_path)
            pred = 1 if res.get("prediction") == "pathology" else 0
            prob = res.get("probability")
            status = 200
            raw = res
        except Exception as e:
            pred = None
            prob = None
            status = f"EXCEPTION: {e}"
            raw = {"error": str(e)}

        elapsed = time.time() - start
        result = {
            "dataset": dataset,
            "study_id": study_id,
            "gt": gt,
            "pred": pred,
            "prob": prob,
            "status": status,
            "elapsed": elapsed,
            "raw": raw,
        }
        results.append(result)

        # Удаляем временный ZIP
        try:
            shutil.rmtree(os.path.dirname(zip_path))
        except Exception:
            pass

        gt_label = "pathology" if gt == 1 else "normal"
        pred_label = "pathology" if pred == 1 else "normal" if pred == 0 else "ERROR"
        correct = "OK" if pred == gt else "FAIL"
        print(f"[{idx+1}/{total}] [{correct}] {dataset}/{study_id} | GT={gt_label} Pred={pred_label} | pack={zip_elapsed:.1f}s infer={elapsed:.1f}s")

    # Сохраняем
    with open(EXTERNAL_RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False, default=str)
    print(f"[SAVE] Результаты сохранены: {EXTERNAL_RESULTS_PATH}")
    return results


def calculate_metrics_for_subset(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Вычисляет метрики для подмножества результатов."""
    total = len(results)
    correct = sum(1 for r in results if r["pred"] == r["gt"])
    tp = sum(1 for r in results if r["gt"] == 1 and r["pred"] == 1)
    fp = sum(1 for r in results if r["gt"] == 0 and r["pred"] == 1)
    tn = sum(1 for r in results if r["gt"] == 0 and r["pred"] == 0)
    fn = sum(1 for r in results if r["gt"] == 1 and r["pred"] == 0)

    accuracy = correct / total if total else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    specificity = tn / (tn + fp) if (tn + fp) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    return {
        "total": total,
        "correct": correct,
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "specificity": round(specificity, 4),
        "f1": round(f1, 4),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
    }


def analyze_errors(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Анализирует ошибки с выявлением закономерностей.
    """
    errors = [r for r in results if r["pred"] != r["gt"]]
    fp = [r for r in errors if r["gt"] == 0 and r["pred"] == 1]
    fn = [r for r in errors if r["gt"] == 1 and r["pred"] == 0]

    # Группировка ошибок по датасетам
    from collections import Counter, defaultdict
    fp_by_dataset = Counter(r["dataset"] for r in fp)
    fn_by_dataset = Counter(r["dataset"] for r in fn)

    # Средняя вероятность ошибок
    fp_mean_prob = sum(r["prob"] for r in fp if r["prob"] is not None) / len(fp) if fp else 0
    fn_mean_prob = sum(r["prob"] for r in fn if r["prob"] is not None) / len(fn) if fn else 0

    # Датасеты с наибольшим числом ошибок
    error_rates = defaultdict(lambda: {"total": 0, "errors": 0})
    for r in results:
        error_rates[r["dataset"]]["total"] += 1
        if r["pred"] != r["gt"]:
            error_rates[r["dataset"]]["errors"] += 1

    dataset_error_rates = {
        ds: {
            "total": v["total"],
            "errors": v["errors"],
            "rate": round(v["errors"] / v["total"], 4) if v["total"] else 0,
        }
        for ds, v in sorted(error_rates.items(), key=lambda x: -x[1]["errors"])
    }

    # Причины ошибок (эвристический анализ)
    reasons = []
    if fp_mean_prob > 0.8:
        reasons.append("Высокая уверенность при FP — модель 'уверена' в патологии на нормальных снимках, возможен доменный сдвиг.")
    elif fp_mean_prob < 0.6:
        reasons.append("Низкая уверенность при FP — модель на грани порога, возможно порог слишком низкий.")
    if fn_mean_prob < 0.4:
        reasons.append("Низкая вероятность при FN — модель 'не замечает' патологию, возможно обучающая выборка не содержала похожие случаи.")
    if len(dataset_error_rates) > 1:
        worst = list(dataset_error_rates.keys())[0]
        reasons.append(f"Наибольшая ошибка в датасете {worst} — возможно специфика протокола или патологии.")

    return {
        "total_errors": len(errors),
        "fp_count": len(fp),
        "fn_count": len(fn),
        "fp_by_dataset": dict(fp_by_dataset),
        "fn_by_dataset": dict(fn_by_dataset),
        "fp_mean_prob": round(fp_mean_prob, 4),
        "fn_mean_prob": round(fn_mean_prob, 4),
        "dataset_error_rates": dataset_error_rates,
        "reasons": reasons,
    }


def run_full_external_testing(client: LungScanClient = None) -> Dict[str, Any]:
    """
    Полный цикл тестирования на внешнем датасете.
    Returns dict с results, metrics, per_dataset_metrics, error_analysis.
    """
    client = client or LungScanClient()
    print("\n[EXTERNAL] Запуск инференса на полном внешнем датасете...")
    results = run_external_inference_tests(client)

    print("\n[EXTERNAL] Расчёт метрик...")
    overall_metrics = calculate_metrics_for_subset(results)

    # Метрики по датасетам
    datasets = sorted(set(r["dataset"] for r in results))
    per_dataset = {}
    for ds in datasets:
        subset = [r for r in results if r["dataset"] == ds]
        per_dataset[ds] = calculate_metrics_for_subset(subset)

    error_analysis = analyze_errors(results)

    return {
        "results": results,
        "overall_metrics": overall_metrics,
        "per_dataset_metrics": per_dataset,
        "error_analysis": error_analysis,
    }
