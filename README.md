# LungScan API

API для автоматического определения патологии лёгких по КТ грудной клетки  
на основе 3D нейросети **MedicalNet (ResNet-18)**.

Модель принимает **DICOM-исследование (ZIP архив)** и возвращает:
- классификацию: `normal` / `pathology`
- вероятность патологии


## Запуск через Docker (CPU)

### 1. Скачать образ
```bash
docker pull ntise/lungscan-api:cpu
```

### 2. Запустить контейнер
```bash
docker run -p 8000:8000 ntise/lungscan-api:cpu
```


### 3. Открыть документацию API
```bash
http://localhost:8000/docs
```
---
Использование в backend

Пример запроса из Python
```python
import requests

with open("study.zip", "rb") as f:
    r = requests.post(
        "http://localhost:8000/predict",
        files={"file": f}
    )

print(r.json())

```

---

## Тестирование на внешнем датасете

В репозитории находится отдельный пакет `lungscan_tester/` для комплексного тестирования API:

- **Форматы входных данных** — проверка валидации ZIP, DICOM, пустых файлов и т.д.
- **Инференс** — прогон внешнего датасета (MosMedData CT Lung Nodule Type III) через API.
- **Отчёты** — автоматическая генерация Markdown-отчётов с метриками и анализом ошибок.

### Быстрый старт

```bash
# Установка зависимостей
pip install -r requirements.txt

# Запуск всех тестов
python run_tests.py

# Или через pytest
pytest lungscan_tester/tests/test_api.py -v
```

После прогона отчёты сохраняются в `reports/`:
- `REPORT_API_FORMATS.md` — форматы данных и валидация
- `REPORT_TESTING.md` — результаты инференса и анализ ошибок (LUNGNODULE Type III)
- `REPORT_CT_LUNGCR.md` — результаты на датасете CT_LUNGCR
- `REPORT_COMBINED.md` — сводный отчёт

Подробнее см. [`lungscan_tester/README.md`](lungscan_tester/README.md).
