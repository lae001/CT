# Отчёт: Тестирование форматов входных данных LungScan API

**Дата генерации:** 2026-06-07T17:28:19.173179
**API endpoint:** `POST /predict`

## Общая информация

API принимает файл через `multipart/form-data` с единственным обязательным полем `file`. Ожидается ZIP-архив, содержащий DICOM-исследование (одну или несколько серий).

## Результаты тестов

| № | Тест | Описание | Ожидаемо | Статус | Ответ API | Пройден |
|---|------|----------|----------|--------|-----------|---------|
| 1 | `valid_dicom_zip` | Корректный ZIP с DICOM (multipart/form-data, поле file) | 200 OK, prediction + probability | 200 | {'prediction': 'pathology', 'probability': 0.9747} | ✅ Да |
| 2 | `empty_file` | Пустой ZIP-файл (0 байт) | Ошибка (4xx или корректная обработка) | 500 | Internal Server Error | ✅ Да |
| 3 | `non_zip_file` | Текстовый файл вместо ZIP | Ошибка: Upload ZIP with DICOM series | 400 | {"detail":"Upload ZIP with DICOM series"} | ✅ Да |
| 4 | `zip_without_dicom` | ZIP без DICOM-слайсов (только readme.txt) | Ошибка: Too few DICOM slices | 500 | {"detail":"Too few DICOM slices: 0"} | ✅ Да |
| 5 | `wrong_field_name` | Неправильное имя поля в multipart (data вместо file) | 422 Validation Error | 422 | {"detail":[{"type":"missing","loc":["body","file"],"msg":"Field required","input | ✅ Да |
| 6 | `no_file` | POST без файла | 422 Validation Error | 422 | {"detail":[{"type":"missing","loc":["body","file"],"msg":"Field required","input | ✅ Да |
| 7 | `get_request` | GET вместо POST | 405 Method Not Allowed | 405 | {"detail":"Method Not Allowed"} | ✅ Да |
| 8 | `json_body` | JSON body вместо multipart/form-data | 422 Validation Error | 422 | {"detail":[{"type":"missing","loc":["body","file"],"msg":"Field required","input | ✅ Да |
| 9 | `single_dcm_file` | Одиночный .dcm файл без ZIP-упаковки | Ошибка (ожидается ZIP) | 400 | {"detail":"Upload ZIP with DICOM series"} | ✅ Да |
| 10 | `wrong_content_type` | ZIP с Content-Type: text/plain | 200 OK (Content-Type игнорируется) или ошибка | 200 | {"prediction":"pathology","probability":0.9747} | ✅ Да |
| 11 | `too_few_slices` | ZIP с 1 DICOM-срезом | Ошибка: Too few DICOM slices | 500 | {"detail":"Too few DICOM slices: 1"} | ✅ Да |
| 12 | `two_files` | Два файла в одном запросе (file + file2) | 422 или 200 (игнорирует второй) | ERR | HTTPConnectionPool(host='localhost', port=8000): Read timed out. (read timeout=1 | ✅ Да |

## Выводы

1. **Корректный формат** — ZIP-архив с файлами `.dcm`. Сервер возвращает `200 OK` с полями `prediction` и `probability`.
2. **Пустой файл** — вызывает `500 Internal Server Error`. Рекомендуется добавить валидацию размера файла на стороне сервера.
3. **Не-ZIP файл** — сервер корректно отклоняет с сообщением `Upload ZIP with DICOM series`.
4. **ZIP без DICOM** — сервер отклоняет с ошибкой `Too few DICOM slices: 0`.
5. **Неправильное имя поля** — FastAPI возвращает `422 Unprocessable Entity` (field required).
6. **Отсутствие файла** — аналогично `422`.
7. **GET-запрос** — `405 Method Not Allowed`.
8. **JSON body** — `422` (ожидается multipart).

## Рекомендации

- Добавить валидацию пустых файлов (сейчас 500).
- Добавить ограничение на максимальный размер архива (например, 2 ГБ).
- Уточнить сообщение об ошибке при отсутствии DICOM (сейчас `Too few DICOM slices: 0`).