"""Запуск тестов инференса и тестов форматов входных данных."""

import os
import json
import time
import tempfile
import zipfile
from typing import List, Dict, Any
import requests

from .api_client import LungScanClient
from .dataset import load_markup, get_study_metadata, DATASET_DIR
from .config import RESULTS_PATH, REPORTS_DIR, EXTERNAL_DATASET_ZIP_DIR


def run_inference_tests(client: LungScanClient = None, dataset_dir: str = DATASET_DIR) -> List[Dict[str, Any]]:
    """
    Прогоняет весь внешний датасет через API и сравнивает с ground truth.
    
    Returns:
        Список результатов по каждому исследованию.
    """
    client = client or LungScanClient()
    markup = load_markup()
    results = []

    for _, row in markup.iterrows():
        study_id = row["study_instance_anon"]
        gt = int(row["pathology"])
        zip_path = os.path.join(dataset_dir, f"{study_id}.zip")

        if not os.path.exists(zip_path):
            print(f"[SKIP] ZIP not found: {zip_path}")
            continue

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
        results.append({
            "study_id": study_id,
            "gt": gt,
            "pred": pred,
            "prob": prob,
            "status": status,
            "elapsed": elapsed,
            "raw": raw,
        })
        print(f"[DONE] {study_id} | GT={gt} Pred={pred} | {elapsed:.1f}s")

    # Сохраняем
    with open(RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False, default=str)
    print(f"[SAVE] Results saved to {RESULTS_PATH}")
    return results


def run_format_tests(client: LungScanClient = None) -> List[Dict[str, Any]]:
    """
    Тестирует различные форматы входных данных.
    
    Returns:
        Список результатов тестов форматов.
    """
    client = client or LungScanClient()
    results = []
    tmpdir = tempfile.mkdtemp()

    # 1. Корректный ZIP с DICOM
    valid_zip = os.path.join(DATASET_DIR, os.listdir(DATASET_DIR)[0])
    r = client.predict_raw(valid_zip)
    results.append({
        "test": "valid_dicom_zip",
        "description": "Корректный ZIP с DICOM",
        "status_code": r.status_code,
        "response": r.json() if r.status_code == 200 else r.text[:500],
        "expected": "200 OK, prediction + probability",
        "passed": r.status_code == 200 and "prediction" in r.json(),
    })

    # 2. Пустой файл
    empty_file = os.path.join(tmpdir, "empty.zip")
    open(empty_file, "wb").close()
    r = client.predict_raw(empty_file)
    results.append({
        "test": "empty_file",
        "description": "Пустой ZIP-файл",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "Ошибка (4xx или корректная обработка)",
        "passed": r.status_code != 200,
    })

    # 3. Не-ZIP файл
    txt_file = os.path.join(tmpdir, "not_a_zip.txt")
    with open(txt_file, "w") as f:
        f.write("not a zip")
    r = client.predict_raw(txt_file)
    results.append({
        "test": "non_zip_file",
        "description": "Текстовый файл вместо ZIP",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "Ошибка: Upload ZIP with DICOM series",
        "passed": "Upload ZIP" in r.text,
    })

    # 4. ZIP без DICOM
    no_dicom = os.path.join(tmpdir, "no_dicom.zip")
    with zipfile.ZipFile(no_dicom, "w") as zf:
        zf.writestr("readme.txt", "hello")
    r = client.predict_raw(no_dicom)
    results.append({
        "test": "zip_without_dicom",
        "description": "ZIP без DICOM-слайсов",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "Ошибка: Too few DICOM slices",
        "passed": "Too few DICOM slices" in r.text,
    })

    # 5. Неправильное имя поля
    r = client.predict_raw(valid_zip, field_name="data")
    results.append({
        "test": "wrong_field_name",
        "description": "Неправильное имя поля в multipart (data вместо file)",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "422 Validation Error",
        "passed": r.status_code == 422,
    })

    # 6. Запрос без файла
    try:
        r = requests.post(client.api_url, timeout=10)
    except Exception as e:
        r = type("obj", (object,), {"status_code": "ERR", "text": str(e)})
    results.append({
        "test": "no_file",
        "description": "POST без файла",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "422 Validation Error",
        "passed": r.status_code == 422,
    })

    # 7. GET запрос
    try:
        r = requests.get(client.api_url, timeout=10)
    except Exception as e:
        r = type("obj", (object,), {"status_code": "ERR", "text": str(e)})
    results.append({
        "test": "get_request",
        "description": "GET вместо POST",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "405 Method Not Allowed",
        "passed": r.status_code == 405,
    })

    # 8. JSON body
    try:
        r = requests.post(client.api_url, json={"file": "test"}, timeout=10)
    except Exception as e:
        r = type("obj", (object,), {"status_code": "ERR", "text": str(e)})
    results.append({
        "test": "json_body",
        "description": "JSON body вместо multipart/form-data",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "422 Validation Error",
        "passed": r.status_code == 422,
    })

    return results


def run_extended_format_tests(client: LungScanClient = None) -> List[Dict[str, Any]]:
    """
    Расширенные тесты форматов входных данных.
    Включает стандартные тесты + дополнительные edge cases.
    """
    client = client or LungScanClient()
    results = []
    tmpdir = tempfile.mkdtemp()

    # Базовый валидный ZIP
    valid_zip = None
    if os.path.isdir(EXTERNAL_DATASET_ZIP_DIR):
        zips = [f for f in os.listdir(EXTERNAL_DATASET_ZIP_DIR) if f.endswith(".zip")]
        if zips:
            valid_zip = os.path.join(EXTERNAL_DATASET_ZIP_DIR, zips[0])
    if not valid_zip and os.path.isdir(DATASET_DIR):
        zips = [f for f in os.listdir(DATASET_DIR) if f.endswith(".zip")]
        if zips:
            valid_zip = os.path.join(DATASET_DIR, zips[0])

    # 1. Корректный ZIP с DICOM
    if valid_zip:
        r = client.predict_raw(valid_zip)
        results.append({
            "test": "valid_dicom_zip",
            "description": "Корректный ZIP с DICOM (multipart/form-data, поле file)",
            "status_code": r.status_code,
            "response": r.json() if r.status_code == 200 else r.text[:500],
            "expected": "200 OK, prediction + probability",
            "passed": r.status_code == 200 and "prediction" in r.json(),
        })

    # 2. Пустой файл
    empty_file = os.path.join(tmpdir, "empty.zip")
    open(empty_file, "wb").close()
    r = client.predict_raw(empty_file)
    results.append({
        "test": "empty_file",
        "description": "Пустой ZIP-файл (0 байт)",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "Ошибка (4xx или корректная обработка)",
        "passed": r.status_code != 200,
    })

    # 3. Не-ZIP файл (txt)
    txt_file = os.path.join(tmpdir, "not_a_zip.txt")
    with open(txt_file, "w") as f:
        f.write("not a zip")
    r = client.predict_raw(txt_file)
    results.append({
        "test": "non_zip_file",
        "description": "Текстовый файл вместо ZIP",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "Ошибка: Upload ZIP with DICOM series",
        "passed": "Upload ZIP" in r.text,
    })

    # 4. ZIP без DICOM
    no_dicom = os.path.join(tmpdir, "no_dicom.zip")
    with zipfile.ZipFile(no_dicom, "w") as zf:
        zf.writestr("readme.txt", "hello")
    r = client.predict_raw(no_dicom)
    results.append({
        "test": "zip_without_dicom",
        "description": "ZIP без DICOM-слайсов (только readme.txt)",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "Ошибка: Too few DICOM slices",
        "passed": "Too few DICOM slices" in r.text,
    })

    # 5. Неправильное имя поля
    if valid_zip:
        r = client.predict_raw(valid_zip, field_name="data")
        results.append({
            "test": "wrong_field_name",
            "description": "Неправильное имя поля в multipart (data вместо file)",
            "status_code": r.status_code,
            "response": r.text[:500],
            "expected": "422 Validation Error",
            "passed": r.status_code == 422,
        })

    # 6. Запрос без файла
    try:
        r = requests.post(client.api_url, timeout=10)
    except Exception as e:
        r = type("obj", (object,), {"status_code": "ERR", "text": str(e)})
    results.append({
        "test": "no_file",
        "description": "POST без файла",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "422 Validation Error",
        "passed": r.status_code == 422,
    })

    # 7. GET запрос
    try:
        r = requests.get(client.api_url, timeout=10)
    except Exception as e:
        r = type("obj", (object,), {"status_code": "ERR", "text": str(e)})
    results.append({
        "test": "get_request",
        "description": "GET вместо POST",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "405 Method Not Allowed",
        "passed": r.status_code == 405,
    })

    # 8. JSON body вместо multipart
    try:
        r = requests.post(client.api_url, json={"file": "test"}, timeout=10)
    except Exception as e:
        r = type("obj", (object,), {"status_code": "ERR", "text": str(e)})
    results.append({
        "test": "json_body",
        "description": "JSON body вместо multipart/form-data",
        "status_code": r.status_code,
        "response": r.text[:500],
        "expected": "422 Validation Error",
        "passed": r.status_code == 422,
    })

    # 9. Одиночный .dcm файл (без ZIP)
    single_dcm = None
    if valid_zip:
        # Извлечём один DICOM из ZIP
        extract_dir = os.path.join(tmpdir, "extract")
        os.makedirs(extract_dir, exist_ok=True)
        with zipfile.ZipFile(valid_zip, "r") as zf:
            for name in zf.namelist():
                if not name.endswith("/"):
                    zf.extract(name, extract_dir)
                    extracted = os.path.join(extract_dir, name)
                    if os.path.isfile(extracted):
                        single_dcm = extracted
                        break
    if single_dcm and os.path.exists(single_dcm):
        r = client.predict_raw(single_dcm, content_type="application/dicom")
        results.append({
            "test": "single_dcm_file",
            "description": "Одиночный .dcm файл без ZIP-упаковки",
            "status_code": r.status_code,
            "response": r.text[:500],
            "expected": "Ошибка (ожидается ZIP)",
            "passed": r.status_code != 200 or "prediction" not in r.json() if r.status_code == 200 else True,
        })

    # 10. Неправильный Content-Type
    if valid_zip:
        r = client.predict_raw(valid_zip, content_type="text/plain")
        results.append({
            "test": "wrong_content_type",
            "description": "ZIP с Content-Type: text/plain",
            "status_code": r.status_code,
            "response": r.text[:500],
            "expected": "200 OK (Content-Type игнорируется) или ошибка",
            "passed": True,  # принимаем любой ответ как наблюдение
        })

    # 11. ZIP с очень малым числом срезов (1-2 DICOM)
    tiny_zip = os.path.join(tmpdir, "tiny.zip")
    if single_dcm:
        with zipfile.ZipFile(tiny_zip, "w") as zf:
            zf.write(single_dcm, "slice.dcm")
        r = client.predict_raw(tiny_zip)
        results.append({
            "test": "too_few_slices",
            "description": "ZIP с 1 DICOM-срезом",
            "status_code": r.status_code,
            "response": r.text[:500],
            "expected": "Ошибка: Too few DICOM slices",
            "passed": "Too few" in r.text or r.status_code != 200,
        })

    # 12. Два ZIP-файла в одном запросе
    if valid_zip and single_dcm:
        try:
            with open(valid_zip, "rb") as f1, open(tiny_zip, "rb") as f2:
                files = {
                    "file": ("first.zip", f1, "application/zip"),
                    "file2": ("second.zip", f2, "application/zip"),
                }
                r = requests.post(client.api_url, files=files, timeout=10)
        except Exception as e:
            r = type("obj", (object,), {"status_code": "ERR", "text": str(e)})
        results.append({
            "test": "two_files",
            "description": "Два файла в одном запросе (file + file2)",
            "status_code": r.status_code,
            "response": r.text[:500],
            "expected": "422 или 200 (игнорирует второй)",
            "passed": True,
        })

    return results


def calculate_metrics(inference_results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Вычисляет метрики качества на основе результатов инференса."""
    total = len(inference_results)
    correct = sum(1 for r in inference_results if r["pred"] == r["gt"])
    tp = sum(1 for r in inference_results if r["gt"] == 1 and r["pred"] == 1)
    fp = sum(1 for r in inference_results if r["gt"] == 0 and r["pred"] == 1)
    tn = sum(1 for r in inference_results if r["gt"] == 0 and r["pred"] == 0)
    fn = sum(1 for r in inference_results if r["gt"] == 1 and r["pred"] == 0)

    accuracy = correct / total if total else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    specificity = tn / (tn + fp) if (tn + fp) else 0.0

    return {
        "total": total,
        "correct": correct,
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "specificity": round(specificity, 4),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
    }
