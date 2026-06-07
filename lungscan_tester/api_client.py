"""Клиент для взаимодействия с LungScan API."""

import requests
from typing import Dict, Any, Optional
from .config import API_URL, DOCS_URL, OPENAPI_URL, INFERENCE_TIMEOUT


class LungScanClient:
    """HTTP-клиент для LungScan API."""

    def __init__(self, api_url: str = API_URL):
        self.api_url = api_url
        self.session = requests.Session()

    def healthcheck(self) -> bool:
        """Проверяет доступность API через /docs."""
        try:
            r = self.session.get(DOCS_URL, timeout=10)
            return r.status_code == 200
        except Exception:
            return False

    def get_openapi_schema(self) -> Optional[Dict[str, Any]]:
        """Возвращает OpenAPI схему."""
        try:
            r = self.session.get(OPENAPI_URL, timeout=10)
            r.raise_for_status()
            return r.json()
        except Exception:
            return None

    def predict(self, file_path: str) -> Dict[str, Any]:
        """
        Отправляет ZIP-архив с DICOM на инференс.
        
        Returns:
            dict с полями prediction, probability и др.
        """
        with open(file_path, "rb") as f:
            files = {"file": (os.path.basename(file_path), f, "application/zip")}
            r = self.session.post(
                self.api_url,
                files=files,
                timeout=INFERENCE_TIMEOUT,
            )
        r.raise_for_status()
        return r.json()

    def predict_raw(self, file_path: str, field_name: str = "file", content_type: Optional[str] = None) -> requests.Response:
        """Отправляет файл с возможностью кастомизации поля и типа."""
        with open(file_path, "rb") as f:
            files = {field_name: (os.path.basename(file_path), f, content_type or "application/zip")}
            return self.session.post(self.api_url, files=files, timeout=INFERENCE_TIMEOUT)


import os  # noqa: E402
