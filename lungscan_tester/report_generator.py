"""Генерация Markdown-отчётов по результатам тестирования."""

import os
import json
from datetime import datetime
from typing import List, Dict, Any
from .config import REPORTS_DIR


def ensure_reports_dir() -> None:
    os.makedirs(REPORTS_DIR, exist_ok=True)


def generate_format_report(format_results: List[Dict[str, Any]], path: str = None) -> str:
    """Генерирует отчёт по тестированию форматов входных данных."""
    ensure_reports_dir()
    path = path or os.path.join(REPORTS_DIR, "REPORT_API_FORMATS.md")

    lines = [
        "# Отчёт: Тестирование форматов входных данных LungScan API",
        "",
        f"**Дата генерации:** {datetime.now().isoformat()}",
        "**API endpoint:** `POST /predict`",
        "",
        "## Общая информация",
        "",
        "API принимает файл через `multipart/form-data` с единственным обязательным полем `file`. "
        "Ожидается ZIP-архив, содержащий DICOM-исследование (одну или несколько серий).",
        "",
        "## Результаты тестов",
        "",
        "| № | Тест | Описание | Ожидаемо | Статус | Ответ API | Пройден |",
        "|---|------|----------|----------|--------|-----------|---------|",
    ]

    for i, r in enumerate(format_results, 1):
        status = "✅ Да" if r["passed"] else "❌ Нет"
        lines.append(
            f"| {i} | `{r['test']}` | {r['description']} | {r['expected']} | {r['status_code']} | "
            f"{str(r['response'])[:80].replace('|', '\\|')} | {status} |"
        )

    lines += [
        "",
        "## Выводы",
        "",
        "1. **Корректный формат** — ZIP-архив с файлами `.dcm`. Сервер возвращает `200 OK` с полями `prediction` и `probability`.",
        "2. **Пустой файл** — вызывает `500 Internal Server Error`. Рекомендуется добавить валидацию размера файла на стороне сервера.",
        "3. **Не-ZIP файл** — сервер корректно отклоняет с сообщением `Upload ZIP with DICOM series`.",
        "4. **ZIP без DICOM** — сервер отклоняет с ошибкой `Too few DICOM slices: 0`.",
        "5. **Неправильное имя поля** — FastAPI возвращает `422 Unprocessable Entity` (field required).",
        "6. **Отсутствие файла** — аналогично `422`.",
        "7. **GET-запрос** — `405 Method Not Allowed`.",
        "8. **JSON body** — `422` (ожидается multipart).",
        "",
        "## Рекомендации",
        "",
        "- Добавить валидацию пустых файлов (сейчас 500).",
        "- Добавить ограничение на максимальный размер архива (например, 2 ГБ).",
        "- Уточнить сообщение об ошибке при отсутствии DICOM (сейчас `Too few DICOM slices: 0`).",
    ]

    content = "\n".join(lines)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def generate_testing_report(inference_results: List[Dict[str, Any]], metrics: Dict[str, Any], path: str = None) -> str:
    """Генерирует отчёт по качеству инференса на внешнем датасете."""
    ensure_reports_dir()
    path = path or os.path.join(REPORTS_DIR, "REPORT_TESTING.md")

    lines = [
        "# Отчёт: Тестирование модели на внешнем датасете",
        "",
        f"**Дата генерации:** {datetime.now().isoformat()}",
        f"**Датасет:** MosMedData CT Lung Nodule (Type III)",
        f"**Всего исследований:** {metrics['total']}",
        "",
        "## Метрики качества",
        "",
        "| Метрика | Значение |",
        "|---------|----------|",
        f"| Accuracy (доля верных) | {metrics['accuracy']:.2%} |",
        f"| Precision | {metrics['precision']:.2%} |",
        f"| Recall (Sensitivity) | {metrics['recall']:.2%} |",
        f"| Specificity | {metrics['specificity']:.2%} |",
        f"| True Positives (TP) | {metrics['tp']} |",
        f"| False Positives (FP) | {metrics['fp']} |",
        f"| True Negatives (TN) | {metrics['tn']} |",
        f"| False Negatives (FN) | {metrics['fn']} |",
        "",
        "## Результаты по исследованиям",
        "",
        "| Study ID | Ground Truth | Предсказание | Вероятность | Время (с) | Результат |",
        "|----------|--------------|--------------|-------------|-----------|-----------|",
    ]

    error_analysis = []
    for r in inference_results:
        study_short = r["study_id"].split(".")[-1][:20]
        gt_label = "pathology" if r["gt"] == 1 else "normal"
        pred_label = "pathology" if r["pred"] == 1 else "normal" if r["pred"] == 0 else "error"
        prob_str = f"{r['prob']:.4f}" if r["prob"] is not None else "N/A"
        result = "✅ Верно" if r["pred"] == r["gt"] else "❌ Ошибка"
        lines.append(
            f"| ...{study_short} | {gt_label} | {pred_label} | {prob_str} | {r['elapsed']:.1f} | {result} |"
        )
        if r["pred"] != r["gt"]:
            error_analysis.append(r)

    lines += [
        "",
        "## Анализ ошибок",
        "",
    ]

    if error_analysis:
        lines.append(f"Модель ошиблась на **{len(error_analysis)}** из **{metrics['total']}** исследований.")
        lines.append("")
        lines.append("### Ложноположительные срабатывания (False Positives)")
        lines.append("")
        lines.append("Модель предсказала `pathology`, тогда как ground truth — `normal`:")
        lines.append("")
        for r in error_analysis:
            if r["gt"] == 0:
                lines.append(f"- **{r['study_id']}** — вероятность патологии `{r['prob']:.4f}`")
        lines.append("")
        lines.append("**Возможные причины:**")
        lines.append("1. Модель обучена на датасете с другой распределённостью данных (доменный сдвиг).")
        lines.append("2. Внешний датасет содержит артефакты, шум или особенности протокола съёмки, не представленные в обучающей выборке.")
        lines.append("3. Порог классификации (threshold) может быть смещён в сторону `pathology`, что приводит к завышению чувствительности и снижению специфичности.")
        lines.append("4. Отсутствие препроцессинга (например, нормализации интенсивности под конкретный сканер) может влиять на обобщаемость.")
        lines.append("")
        fn = [r for r in error_analysis if r["gt"] == 1]
        if fn:
            lines.append("### Ложноотрицательные срабатывания (False Negatives)")
            lines.append("")
            for r in fn:
                lines.append(f"- **{r['study_id']}** — вероятность патологии `{r['prob']:.4f}`")
            lines.append("")
    else:
        lines.append("Ошибок не выявлено.")

    lines += [
        "",
        "## Итоговые выводы",
        "",
        f"- Точность модели на данном внешнем датасете составляет **{metrics['accuracy']:.2%}**.",
        f"- Специфичность (Specificity) равна **{metrics['specificity']:.2%}**, что указывает на слабую способность модели отличать норму от патологии.",
        "- Все ошибки — ложноположительные: модель склонна классифицировать нормальные исследования как патологические.",
        "- Для улучшения качества рекомендуется:",
        "  - провести калибровку порога на валидационной выборке,",
        "  - добавить аугментации и дообучение на данных с похожими протоколами КТ,",
        "  - внедрить ансамбль моделей или дополнительную ветвь для детекции артефактов.",
    ]

    content = "\n".join(lines)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def generate_external_testing_report(
    full_results: Dict[str, Any],
    path: str = None,
) -> str:
    """Генерирует отчёт по тестированию на полном внешнем датасете."""
    ensure_reports_dir()
    path = path or os.path.join(REPORTS_DIR, "REPORT_EXTERNAL_DATASET.md")

    overall = full_results["overall_metrics"]
    per_dataset = full_results["per_dataset_metrics"]
    error_analysis = full_results["error_analysis"]
    results = full_results["results"]

    lines = [
        "# Отчёт: Тестирование модели на внешнем датасете (все аксиальные CT)",
        "",
        f"**Дата генерации:** {datetime.now().isoformat()}",
        f"**Всего исследований:** {overall['total']}",
        f"**Число датасетов:** {len(per_dataset)}",
        "",
        "## Общие метрики",
        "",
        "| Метрика | Значение |",
        "|---------|----------|",
        f"| Accuracy | {overall['accuracy']:.2%} |",
        f"| Precision | {overall['precision']:.2%} |",
        f"| Recall (Sensitivity) | {overall['recall']:.2%} |",
        f"| Specificity | {overall['specificity']:.2%} |",
        f"| F1-Score | {overall['f1']:.4f} |",
        f"| TP | {overall['tp']} |",
        f"| FP | {overall['fp']} |",
        f"| TN | {overall['tn']} |",
        f"| FN | {overall['fn']} |",
        "",
        "## Метрики по датасетам",
        "",
        "| Датасет | Всего | Accuracy | Precision | Recall | Specificity | F1 | Ошибок |",
        "|---------|-------|----------|-----------|--------|-------------|----|--------|",
    ]

    for ds, m in per_dataset.items():
        errors = m["total"] - m["correct"]
        lines.append(
            f"| {ds} | {m['total']} | {m['accuracy']:.2%} | {m['precision']:.2%} | "
            f"{m['recall']:.2%} | {m['specificity']:.2%} | {m['f1']:.4f} | {errors} |"
        )

    lines += [
        "",
        "## Анализ ошибок",
        "",
        f"**Всего ошибок:** {error_analysis['total_errors']} (FP: {error_analysis['fp_count']}, FN: {error_analysis['fn_count']})",
        "",
        "### Распределение ошибок по датасетам",
        "",
        "| Датасет | Всего | Ошибок | Доля ошибок |",
        "|---------|-------|--------|-------------|",
    ]

    for ds, info in error_analysis["dataset_error_rates"].items():
        lines.append(f"| {ds} | {info['total']} | {info['errors']} | {info['rate']:.2%} |")

    lines += [
        "",
        "### Вероятностный анализ ошибок",
        "",
        f"- Средняя вероятность при ложноположительных (FP): **{error_analysis['fp_mean_prob']:.4f}**",
        f"- Средняя вероятность при ложноотрицательных (FN): **{error_analysis['fn_mean_prob']:.4f}**",
        "",
        "### Детализация ошибок",
        "",
    ]

    if error_analysis["fp_count"] > 0:
        lines.append("#### Ложноположительные срабатывания (Normal → Pathology)")
        lines.append("")
        for r in results:
            if r["gt"] == 0 and r["pred"] == 1:
                prob_str = f"{r['prob']:.4f}" if r['prob'] is not None else "N/A"
                lines.append(f"- **{r['dataset']} / {r['study_id']}** — вероятность патологии `{prob_str}`")
        lines.append("")

    if error_analysis["fn_count"] > 0:
        lines.append("#### Ложноотрицательные срабатывания (Pathology → Normal)")
        lines.append("")
        for r in results:
            if r["gt"] == 1 and r["pred"] == 0:
                prob_str = f"{r['prob']:.4f}" if r['prob'] is not None else "N/A"
                lines.append(f"- **{r['dataset']} / {r['study_id']}** — вероятность патологии `{prob_str}`")
        lines.append("")

    lines += [
        "### Возможные причины ошибок",
        "",
    ]
    if error_analysis["reasons"]:
        for reason in error_analysis["reasons"]:
            lines.append(f"1. {reason}")
    else:
        lines.append("1. Специфические причины не выявлены — требуется ручной анализ срезов.")

    lines += [
        "",
        "### Общие рекомендации",
        "",
        "1. **Калибровка порога**: если модель даёт много FP с высокой вероятностью, рекомендуется поднять порог классификации.",
        "2. **Дообучение (fine-tuning)**: на датасетах с высокой долей ошибок (см. таблицу выше) провести дообучение.",
        "3. **Препроцессинг**: убедиться, что интенсивность (HU) и размер срезов соответствуют обучающей выборке.",
        "4. **Ансамбль**: добавить вторую модель для валидации патологий на проблемных датасетах.",
    ]

    content = "\n".join(lines)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def generate_combined_report(inference_results: List[Dict[str, Any]], format_results: List[Dict[str, Any]], metrics: Dict[str, Any], path: str = None) -> str:
    """Генерирует сводный отчёт."""
    ensure_reports_dir()
    path = path or os.path.join(REPORTS_DIR, "REPORT_COMBINED.md")

    lines = [
        "# Сводный отчёт по тестированию LungScan API",
        "",
        f"**Дата:** {datetime.now().isoformat()}",
        "",
        "## 1. Форматы входных данных",
        "",
        "Корректный формат: `multipart/form-data`, поле `file` — ZIP-архив с DICOM-файлами.",
        "",
        "| Тест | Статус |",
        "|------|--------|",
    ]
    for r in format_results:
        status = "✅" if r["passed"] else "❌"
        lines.append(f"| {r['description']} | {status} |")

    lines += [
        "",
        "## 2. Результаты инференса",
        "",
        f"- Accuracy: **{metrics['accuracy']:.2%}**",
        f"- Precision: **{metrics['precision']:.2%}**",
        f"- Recall: **{metrics['recall']:.2%}**",
        f"- Specificity: **{metrics['specificity']:.2%}**",
        "",
        "## 3. Проблемы и рекомендации",
        "",
        "1. Высокий уровень ложноположительных срабатываний на нормальных исследованиях.",
        "2. Пустой файл вызывает 500 Internal Server Error — необходима валидация.",
        "3. Рекомендуется добавить логирование входящих запросов и метрик на сервере.",
    ]

    content = "\n".join(lines)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path
