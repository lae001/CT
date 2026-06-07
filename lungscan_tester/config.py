"""Конфигурация тестирования."""

import os

# URL эндпоинта инференса
API_URL = os.getenv("LUNGSCAN_API_URL", "http://localhost:8000/predict")
DOCS_URL = os.getenv("LUNGSCAN_API_DOCS", "http://localhost:8000/docs")
OPENAPI_URL = os.getenv("LUNGSCAN_API_OPENAPI", "http://localhost:8000/openapi.json")

# Пути к данным
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET_DIR = os.path.join(BASE_DIR, "test_dataset")
MARKUP_PATH = os.path.join(BASE_DIR, "markup_anon.xlsx")
RESULTS_PATH = os.path.join(BASE_DIR, "test_results.json")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")

# Внешний датасет (все аксиальные CT)
EXTERNAL_DATASET_ZIP_DIR = os.path.join(BASE_DIR, "test_dataset_external")
EXTERNAL_MARKUP_PATH = os.path.join(BASE_DIR, "external_markup.xlsx")
EXTERNAL_METADATA_PATH = os.path.join(BASE_DIR, "external_metadata.json")
EXTERNAL_RESULTS_PATH = os.path.join(BASE_DIR, "external_test_results.json")

# Таймауты
INFERENCE_TIMEOUT = int(os.getenv("INFERENCE_TIMEOUT", "600"))
