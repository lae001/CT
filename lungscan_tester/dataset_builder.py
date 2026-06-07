"""Сканирование, фильтрация аксиальных CT и сборка внешнего датасета."""

import os
import re
import zipfile
import tempfile
import shutil
from typing import List, Dict, Any, Optional, Tuple

import pandas as pd
import pydicom

from .config import (
    BASE_DIR,
    EXTERNAL_DATASET_ZIP_DIR,
    EXTERNAL_MARKUP_PATH,
    EXTERNAL_METADATA_PATH,
)


def is_dicom_file(path: str) -> bool:
    """Проверяет, является ли файл DICOM по магическим байтам."""
    try:
        # Быстрая проверка: читаем только первые 132 байта
        with open(path, "rb") as f:
            header = f.read(132)
        if len(header) < 132:
            return False
        return header[128:132] == b"DICM"
    except Exception:
        return False


def get_dicom_orientation(path: str) -> Optional[str]:
    """
    Определяет ориентацию DICOM-среза (быстро, читаем только нужные теги).
    Returns: 'axial', 'coronal', 'sagittal' или None.
    """
    try:
        ds = pydicom.dcmread(
            path,
            stop_before_pixels=True,
            specific_tags=[
                pydicom.tag.Tag("ImageOrientationPatient"),
                pydicom.tag.Tag("Modality"),
            ],
        )
        iop = ds.get("ImageOrientationPatient")
        if iop is None:
            modality = ds.get("Modality", "")
            if modality == "CT":
                return "axial"
            return None

        iop = [float(x) for x in iop]
        row_cos = iop[:3]
        col_cos = iop[3:6]

        def norm(v):
            return [round(x, 2) for x in v]

        r = norm(row_cos)
        c = norm(col_cos)

        if abs(r[0]) > 0.9 and abs(c[1]) > 0.9:
            return "axial"
        if abs(r[0]) > 0.9 and abs(c[2]) > 0.9:
            return "coronal"
        if abs(r[1]) > 0.9 and abs(c[2]) > 0.9:
            return "sagittal"
        if abs(row_cos[0]) > 0.8 and abs(col_cos[1]) > 0.8:
            return "axial"
        return "other"
    except Exception:
        return None


def find_study_folders(root_dir: str = BASE_DIR) -> List[Tuple[str, str]]:
    """
    Находит все папки с DICOM-исследованиями.
    Returns: список (dataset_name, study_folder_path).
    """
    studies = []
    for name in sorted(os.listdir(root_dir)):
        if not name.startswith("CT_PRO"):
            continue
        dataset_path = os.path.join(root_dir, name)
        if not os.path.isdir(dataset_path):
            continue
        for sub in sorted(os.listdir(dataset_path)):
            sub_path = os.path.join(dataset_path, sub)
            if os.path.isdir(sub_path):
                # Проверяем, есть ли DICOM-файлы внутри
                studies.append((name, sub_path))
    return studies


def classify_study_orientation(study_dir: str, max_samples: int = 3) -> Dict[str, Any]:
    """
    Определяет ориентацию исследования по нескольким DICOM-файлам.
    Returns dict с полями orientation, confidence, modality, slices_count.
    """
    dicom_files = []
    for root, _, files in os.walk(study_dir):
        for f in files:
            fp = os.path.join(root, f)
            if is_dicom_file(fp):
                dicom_files.append(fp)
                if len(dicom_files) >= max_samples:
                    break
        if len(dicom_files) >= max_samples:
            break

    if not dicom_files:
        return {"orientation": None, "confidence": 0, "modality": None, "slices_count": 0}

    orientations = []
    modalities = set()
    for fp in dicom_files[:max_samples]:
        try:
            ds = pydicom.dcmread(
                fp,
                stop_before_pixels=True,
                specific_tags=[
                    pydicom.tag.Tag("Modality"),
                    pydicom.tag.Tag("ImageOrientationPatient"),
                ],
            )
            modalities.add(ds.get("Modality", "UNKNOWN"))
        except Exception:
            pass
        orientations.append(get_dicom_orientation(fp))

    valid = [o for o in orientations if o is not None]
    if not valid:
        return {"orientation": None, "confidence": 0, "modality": ",".join(modalities), "slices_count": len(dicom_files)}

    from collections import Counter
    c = Counter(valid)
    orientation = c.most_common(1)[0][0]
    confidence = c[orientation] / len(valid)
    return {
        "orientation": orientation,
        "confidence": confidence,
        "modality": ",".join(sorted(modalities)),
        "slices_count": len(dicom_files),
    }


def find_axial_ct_studies(root_dir: str = BASE_DIR) -> List[Dict[str, Any]]:
    """
    Сканирует все CT_PRO* папки и возвращает только аксиальные CT-исследования.
    """
    studies = []
    study_folders = find_study_folders(root_dir)
    print(f"[SCAN] Найдено {len(study_folders)} исследований для анализа...")

    for i, (dataset_name, study_path) in enumerate(study_folders, 1):
        info = classify_study_orientation(study_path)
        if info["orientation"] == "axial" and "CT" in (info["modality"] or ""):
            studies.append({
                "dataset": dataset_name,
                "study_id": os.path.basename(study_path),
                "study_path": study_path,
                **info,
            })
        if i % 50 == 0:
            print(f"[SCAN] Обработано {i}/{len(study_folders)}...")

    print(f"[SCAN] Аксиальных CT-исследований: {len(studies)}")
    return studies


def load_markup_for_dataset(dataset_dir: str) -> Optional[pd.DataFrame]:
    """
    Ищет и загружает Excel-разметку для данной папки датасета.
    Нормализует имена колонок.
    """
    xlsx_files = [f for f in os.listdir(dataset_dir) if f.endswith(".xlsx") and not f.startswith("~")]
    if not xlsx_files:
        return None

    markup_path = os.path.join(dataset_dir, xlsx_files[0])
    try:
        df = pd.read_excel(markup_path)
    except Exception as e:
        print(f"[WARN] Не удалось загрузить {markup_path}: {e}")
        return None

    # Нормализация колонок
    col_map = {}
    for c in df.columns:
        low = str(c).lower().strip()
        if low in ("study_uid", "study_instance_anon", "study_instance", "study_id"):
            col_map[c] = "study_id"
        elif low in ("pathology", "pathology", "patology", "target pathology"):
            col_map[c] = "label"
        elif "unnamed" in low:
            # Иногда unnamed колонка содержит индекс — удалим её
            pass

    # Если не нашли study_id, попробуем найти по паттерну
    if "study_id" not in col_map.values():
        for c in df.columns:
            if any(kw in str(c).lower() for kw in ["study", "uid", "anon"]):
                col_map[c] = "study_id"
                break

    if "label" not in col_map.values():
        for c in df.columns:
            if any(kw in str(c).lower() for kw in ["patholog", "patolog", "target", "label"]):
                col_map[c] = "label"
                break

    df = df.rename(columns=col_map)

    # Удаляем unnamed колонки
    unnamed = [c for c in df.columns if "unnamed" in str(c).lower()]
    df = df.drop(columns=unnamed, errors="ignore")

    if "study_id" not in df.columns or "label" not in df.columns:
        print(f"[WARN] Не удалось распознать колонки в {markup_path}, колонки: {list(df.columns)}")
        return None

    return df[["study_id", "label"]]


def build_external_dataset(
    output_zip_dir: str = EXTERNAL_DATASET_ZIP_DIR,
    output_markup: str = EXTERNAL_MARKUP_PATH,
    output_metadata: str = EXTERNAL_METADATA_PATH,
    root_dir: str = BASE_DIR,
) -> Dict[str, Any]:
    """
    Собирает внешний датасет:
    1. Находит все аксиальные CT-исследования
    2. Создаёт ZIP-архивы
    3. Агрегирует разметку из Excel
    4. Фильтрует дефекты (-1, D)
    """
    os.makedirs(output_zip_dir, exist_ok=True)

    axial_studies = find_axial_ct_studies(root_dir)
    if not axial_studies:
        print("[ERROR] Не найдено аксиальных CT-исследований.")
        return {"total": 0, "included": 0, "excluded_defects": 0, "zips": []}

    # Загружаем разметку по датасетам
    dataset_markups = {}
    for study in axial_studies:
        ds = study["dataset"]
        if ds not in dataset_markups:
            dataset_dir = os.path.join(root_dir, ds)
            df = load_markup_for_dataset(dataset_dir)
            dataset_markups[ds] = df

    # Собираем
    all_rows = []
    zips_created = []
    excluded_defects = 0
    included = 0

    for study in axial_studies:
        ds = study["dataset"]
        study_id = study["study_id"]
        markup_df = dataset_markups.get(ds)

        if markup_df is None:
            print(f"[SKIP] {ds}/{study_id} — нет разметки")
            continue

        row = markup_df[markup_df["study_id"] == study_id]
        if row.empty:
            print(f"[SKIP] {ds}/{study_id} — не найден в разметке")
            continue

        label = row.iloc[0]["label"]
        label_str = str(label).strip().upper()

        # Фильтруем дефекты
        if label_str in ("-1", "D", "Д", "DEFECT"):
            excluded_defects += 1
            print(f"[DEFECT] {ds}/{study_id} — метка '{label}' (исключено)")
            continue

        # Пытаемся привести к int
        try:
            label_int = int(float(label))
        except (ValueError, TypeError):
            print(f"[SKIP] {ds}/{study_id} — непонятная метка '{label}'")
            continue

        # Создаём ZIP с декомпрессией сжатых DICOM (API не поддерживает JPEG Lossless)
        # Путь внутри ZIP начинается с study_uid, без префикса датасета
        zip_path = os.path.join(output_zip_dir, f"{study_id}.zip")
        if not os.path.exists(zip_path):
            import io
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for root, dirs, files in os.walk(study["study_path"]):
                    for filename in files:
                        filepath = os.path.join(root, filename)
                        arcname = os.path.relpath(filepath, os.path.dirname(study["study_path"]))
                        if not arcname.lower().endswith(".dcm"):
                            arcname = arcname + ".dcm"

                        # Проверяем, является ли файл DICOM
                        if not is_dicom_file(filepath):
                            continue

                        # Читаем DICOM
                        try:
                            ds = pydicom.dcmread(filepath, force=True)
                        except Exception:
                            continue

                        # Декомпрессия если нужно
                        if hasattr(ds, 'file_meta') and ds.file_meta.TransferSyntaxUID.is_compressed:
                            try:
                                arr = ds.pixel_array
                                ds.PixelData = arr.tobytes()
                                ds.file_meta.TransferSyntaxUID = pydicom.uid.ImplicitVRLittleEndian
                                # Обновляем SamplesPerPixel и пр. если нужно
                                # Сохраняем в BytesIO
                                buffer = io.BytesIO()
                                ds.save_as(buffer, write_like_original=False)
                                zf.writestr(arcname, buffer.getvalue())
                            except Exception as e:
                                print(f"[WARN] Не удалось декомпрессировать {filepath}: {e}")
                                continue
                        else:
                            zf.write(filepath, arcname)
            print(f"[ZIP] {zip_path}")
        else:
            print(f"[EXIST] {zip_path}")

        zips_created.append(zip_path)
        all_rows.append({
            "dataset": ds,
            "study_id": study_id,
            "label": label_int,
            "orientation": study["orientation"],
            "modality": study["modality"],
            "slices_count": study["slices_count"],
        })
        included += 1

    markup_df_all = pd.DataFrame(all_rows)
    markup_df_all.to_excel(output_markup, index=False)
    print(f"[SAVE] Разметка сохранена: {output_markup}")

    # Метаданные
    metadata = {
        "total_studies": len(axial_studies),
        "included": included,
        "excluded_defects": excluded_defects,
        "datasets": sorted(set(s["dataset"] for s in axial_studies)),
    }
    import json
    with open(output_metadata, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
    print(f"[SAVE] Метаданные: {output_metadata}")

    return {
        "total": len(axial_studies),
        "included": included,
        "excluded_defects": excluded_defects,
        "zips": zips_created,
        "markup": markup_df_all,
        "metadata": metadata,
    }


def build_temp_decompressed_zip(study_path: str) -> str:
    """
    Создаёт временный ZIP-архив с декомпрессированными DICOM-файлами.
    API не поддерживает сжатые DICOM (JPEG Lossless), поэтому перекодируем
    в Implicit VR Little Endier.
    
    Returns: путь к временному ZIP-файлу.
    """
    import tempfile, io
    tmpdir = tempfile.mkdtemp()
    study_name = os.path.basename(study_path)
    zip_path = os.path.join(tmpdir, f"{study_name}.zip")
    
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(study_path):
            for filename in files:
                filepath = os.path.join(root, filename)
                arcname = os.path.relpath(filepath, os.path.dirname(study_path))
                if not arcname.lower().endswith(".dcm"):
                    arcname = arcname + ".dcm"
                
                if not is_dicom_file(filepath):
                    continue
                
                try:
                    ds = pydicom.dcmread(filepath, force=True)
                except Exception:
                    continue
                
                if hasattr(ds, 'file_meta') and ds.file_meta.TransferSyntaxUID.is_compressed:
                    try:
                        arr = ds.pixel_array
                        ds.PixelData = arr.tobytes()
                        ds.file_meta.TransferSyntaxUID = pydicom.uid.ImplicitVRLittleEndian
                        buffer = io.BytesIO()
                        ds.save_as(buffer, write_like_original=False)
                        zf.writestr(arcname, buffer.getvalue())
                    except Exception as e:
                        print(f"[WARN] Не удалось декомпрессировать {filepath}: {e}")
                        continue
                else:
                    zf.write(filepath, arcname)
    
    return zip_path


def load_external_markup(path: str = EXTERNAL_MARKUP_PATH) -> pd.DataFrame:
    """Загружает агрегированную разметку внешнего датасета."""
    return pd.read_excel(path)
