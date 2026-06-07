"""Утилиты для подготовки внешнего датасета."""

import os
import zipfile
import pandas as pd
from typing import List, Dict
from .config import DATASET_DIR, MARKUP_PATH


def ensure_dataset_dir() -> None:
    """Создаёт директорию для тестового датасета."""
    os.makedirs(DATASET_DIR, exist_ok=True)


def build_study_zip(study_dir: str, output_dir: str = DATASET_DIR) -> str:
    """
    Упаковывает директорию исследования в ZIP-архив.
    
    Args:
        study_dir: путь к папке исследования (первый уровень).
        output_dir: куда сохранить ZIP.
    
    Returns:
        Путь к созданному ZIP-файлу.
    """
    ensure_dataset_dir()
    study_name = os.path.basename(study_dir)
    zip_path = os.path.join(output_dir, f"{study_name}.zip")
    
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(study_dir):
            for filename in files:
                filepath = os.path.join(root, filename)
                arcname = os.path.relpath(filepath, ".")
                zf.write(filepath, arcname)
    return zip_path


def build_all_zips(base_dir: str = ".", output_dir: str = DATASET_DIR) -> List[str]:
    """
    Находит все исследования в base_dir и упаковывает их.
    
    Returns:
        Список путей к созданным ZIP-архивам.
    """
    ensure_dataset_dir()
    zips = []
    for name in sorted(os.listdir(base_dir)):
        if name.startswith("1.2.643.") and os.path.isdir(os.path.join(base_dir, name)):
            zip_path = build_study_zip(os.path.join(base_dir, name), output_dir)
            zips.append(zip_path)
    return zips


def load_markup(path: str = MARKUP_PATH) -> pd.DataFrame:
    """Загружает разметку из Excel."""
    return pd.read_excel(path)


def get_study_metadata(study_id: str, markup_df: pd.DataFrame) -> Dict:
    """Возвращает метаданные исследования из разметки."""
    row = markup_df[markup_df["study_instance_anon"] == study_id]
    if row.empty:
        return {}
    return row.iloc[0].to_dict()
