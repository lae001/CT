"""Командная утилита для запуска полного цикла тестирования."""

import sys
from .api_client import LungScanClient
from .dataset import build_all_zips
from .dataset_builder import build_external_dataset, load_external_markup
from .test_runner import run_extended_format_tests, calculate_metrics
from .external_dataset_tester import run_full_external_testing
from .report_generator import (
    generate_format_report,
    generate_testing_report,
    generate_combined_report,
    generate_external_testing_report,
)


def main():
    client = LungScanClient()
    if not client.healthcheck():
        print("[ERROR] API недоступно. Убедитесь, что контейнер запущен на http://localhost:8000")
        sys.exit(1)
    print("[OK] API доступно.")

    # Этап 1: сборка внешнего датасета
    print("\n[1/5] Сканирование и сборка внешнего датасета (аксиальные CT)...")
    build_info = build_external_dataset()
    print(f"       Найдено аксиальных CT: {build_info['total']}")
    print(f"       Включено в датасет: {build_info['included']}")
    print(f"       Исключено дефектов (-1/D): {build_info['excluded_defects']}")
    print(f"       ZIP-архивов создано: {len(build_info['zips'])}")

    # Этап 2: тесты форматов
    print("\n[2/5] Расширенное тестирование форматов входных данных...")
    format_results = run_extended_format_tests(client)
    for r in format_results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"       {r['test']}: {status} ({r['status_code']})")
    generate_format_report(format_results, path="reports/REPORT_API_FORMATS_EXTENDED.md")
    print("       Отчёт сохранён: reports/REPORT_API_FORMATS_EXTENDED.md")

    # Этап 3: инференс на внешнем датасете
    print("\n[3/5] Прогон внешнего датасета через API...")
    full_results = run_full_external_testing(client)
    overall = full_results["overall_metrics"]
    print(f"       Accuracy: {overall['accuracy']:.2%}")
    print(f"       Precision: {overall['precision']:.2%}")
    print(f"       Recall: {overall['recall']:.2%}")
    print(f"       Specificity: {overall['specificity']:.2%}")
    print(f"       F1: {overall['f1']:.4f}")
    generate_external_testing_report(full_results)
    print("       Отчёт сохранён: reports/REPORT_EXTERNAL_DATASET.md")

    # Этап 4: инференс на legacy датасете (CT_PRO5) для совместимости
    print("\n[4/5] Прогон legacy-датасета (CT_PRO5)...")
    from .test_runner import run_inference_tests
    from .dataset import load_markup
    import os
    if os.path.exists("markup_anon.xlsx"):
        inference_results = run_inference_tests(client)
        metrics = calculate_metrics(inference_results)
        print(f"       Accuracy: {metrics['accuracy']:.2%}")
        generate_testing_report(inference_results, metrics)
        print("       Отчёт сохранён: reports/REPORT_TESTING.md")
    else:
        print("       Разметка CT_PRO5 не найдена, пропуск.")

    # Этап 5: сводный отчёт
    print("\n[5/5] Генерация сводного отчёта...")
    # Для combined используем legacy-результаты, если есть
    if os.path.exists("test_results.json"):
        import json
        with open("test_results.json", "r", encoding="utf-8") as f:
            legacy_results = json.load(f)
        legacy_metrics = calculate_metrics(legacy_results)
        generate_combined_report(legacy_results, format_results, legacy_metrics)
        print("       Отчёт сохранён: reports/REPORT_COMBINED.md")
    else:
        print("       Legacy-результаты не найдены, сводный отчёт пропущен.")

    print("\n[✓] Все тесты завершены.")
    print("\nСгенерированные отчёты:")
    print("  - reports/REPORT_API_FORMATS_EXTENDED.md — форматы входных данных")
    print("  - reports/REPORT_EXTERNAL_DATASET.md — тестирование на полном внешнем датасете")
    print("  - reports/REPORT_TESTING.md — legacy тестирование CT_PRO5")
    return 0


if __name__ == "__main__":
    sys.exit(main())
