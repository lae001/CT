"""Pytest-тесты для LungScan API."""

import os
import pytest
import tempfile
import zipfile

from lungscan_tester.api_client import LungScanClient
from lungscan_tester.dataset import build_study_zip, load_markup
from lungscan_tester.test_runner import run_format_tests, run_inference_tests, calculate_metrics
from lungscan_tester.config import DATASET_DIR


@pytest.fixture(scope="module")
def client():
    """Фикстура HTTP-клиента."""
    c = LungScanClient()
    if not c.healthcheck():
        pytest.skip("API недоступно")
    return c


@pytest.fixture(scope="module")
def valid_zip():
    """Возвращает путь к существующему корректному ZIP."""
    zips = [f for f in os.listdir(DATASET_DIR) if f.endswith(".zip")]
    if not zips:
        pytest.skip("Нет подготовленных ZIP-архивов")
    return os.path.join(DATASET_DIR, zips[0])


class TestApiFormats:
    """Тесты корректности обработки различных форматов."""

    def test_predict_valid_zip(self, client, valid_zip):
        """Корректный ZIP возвращает 200 и содержит prediction."""
        r = client.predict_raw(valid_zip)
        assert r.status_code == 200
        data = r.json()
        assert "prediction" in data
        assert "probability" in data
        assert data["prediction"] in ("normal", "pathology")

    def test_predict_empty_file(self, client):
        """Пустой файл не должен возвращать 200."""
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as f:
            pass
        r = client.predict_raw(f.name)
        os.unlink(f.name)
        assert r.status_code != 200

    def test_predict_non_zip(self, client):
        """Не-ZIP файл отклоняется."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("not a zip")
        r = client.predict_raw(f.name)
        os.unlink(f.name)
        assert "Upload ZIP" in r.text

    def test_predict_zip_no_dicom(self, client):
        """ZIP без DICOM отклоняется."""
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as f:
            with zipfile.ZipFile(f.name, "w") as zf:
                zf.writestr("readme.txt", "hello")
        r = client.predict_raw(f.name)
        os.unlink(f.name)
        assert "Too few DICOM slices" in r.text

    def test_wrong_field_name(self, client, valid_zip):
        """Неправильное имя поля вызывает 422."""
        r = client.predict_raw(valid_zip, field_name="data")
        assert r.status_code == 422

    def test_no_file(self, client):
        """POST без файла вызывает 422."""
        import requests
        r = requests.post(client.api_url, timeout=10)
        assert r.status_code == 422

    def test_get_request(self, client):
        """GET запрос отклоняется."""
        import requests
        r = requests.get(client.api_url, timeout=10)
        assert r.status_code == 405


class TestInference:
    """Тесты инференса на внешнем датасете."""

    def test_markup_loaded(self):
        """Разметка загружается корректно."""
        df = load_markup()
        assert not df.empty
        assert "study_instance_anon" in df.columns
        assert "pathology" in df.columns

    def test_inference_runs(self, client):
        """Инференс отрабатывает без исключений."""
        results = run_inference_tests(client)
        assert len(results) > 0
        for r in results:
            assert r["status"] == 200
            assert r["pred"] in (0, 1)
            assert 0.0 <= r["prob"] <= 1.0

    def test_metrics_calculated(self, client):
        """Метрики корректно вычисляются."""
        results = run_inference_tests(client)
        metrics = calculate_metrics(results)
        assert metrics["total"] == len(results)
        assert 0.0 <= metrics["accuracy"] <= 1.0
