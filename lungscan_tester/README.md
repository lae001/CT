# LungScan Tester

Отдельный пакет для тестирования LungScan API на внешних датасетах MosMedData:
- **CT_PRO5** — CT Lung Nodule Type III (5 исследований)
- **CT_LUNGCR** — Chest CT with pathology (13 исследований)

## Структура

```
lungscan_tester/
├── __init__.py
├── api_client.py          # HTTP-клиент для API
├── config.py              # Конфигурация и пути
├── dataset.py             # Подготовка ZIP-архивов из DICOM
├── test_runner.py         # Логика прогона тестов (форматы + инференс)
├── report_generator.py    # Генерация Markdown-отчётов
├── cli.py                 # Командный интерфейс
└── tests/
    └── test_api.py        # Pytest-тесты
```

## Быстрый старт

### 1. Установка зависимостей

```bash
pip install -r requirements.txt
```

### 2. Запуск API

Убедитесь, что контейнер запущен:

```bash
docker run -d --name lungscan-api -p 8000:8000 ntise/lungscan-api:cpu
```

### 3. Запуск всех тестов

```bash
python run_tests.py
```

Или через pytest:

```bash
pytest lungscan_tester/tests/test_api.py -v
```

### 4. Результаты

После прогона в директории `reports/` создаются:

- `REPORT_API_FORMATS.md` — отчёт по форматам входных данных
- `REPORT_CT_PRO5.md` — результаты инференса на CT_PRO5 (5 кейсов)
- `REPORT_CT_LUNGCR.md` — результаты инференса на CT_LUNGCR (13 кейсов)
- `REPORT_COMBINED.md` — сводный отчёт

## Датасеты

### CT_PRO5
- **Разметка:** `CT_PRO5/markup_anon.xlsx`
- **Mapping:** Прямое (`study_instance_anon` = имя папки)
- **pathology=1** — патология, **pathology=0** — норма

### CT_LUNGCR
- **Разметка:** `CT_LUNGCR/FT_CT_LUNGCR_I_1.0.0_public_fm.xlsx`
- **Mapping:** Предполагаемый (алфавитный порядок папок = порядок записей в Excel)
- **pathology=1** — патология, **pathology=0** — норма, **D** — неопределено (возможно опечатка)

## Переменные окружения

| Переменная | Описание | По умолчанию |
|------------|----------|--------------|
| `LUNGSCAN_API_URL` | URL эндпоинта | `http://localhost:8000/predict` |
| `INFERENCE_TIMEOUT` | Таймаут запроса (сек) | `600` |
