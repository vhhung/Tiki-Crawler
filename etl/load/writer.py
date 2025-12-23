from pathlib import Path
from typing import Dict, List

from src.utils.jsonio import save_json


def products_dir(out_dir: Path) -> Path:
    return out_dir / "products"


def errors_dir(out_dir: Path) -> Path:
    return out_dir / "errors"


def write_products_batch(out_dir: Path, file_index: int, batch: List[Dict]) -> None:
    p = products_dir(out_dir) / f"products_{file_index:06d}.json"
    save_json(p, batch)


def write_errors_batch(out_dir: Path, file_index: int, batch: List[Dict]) -> None:
    p = errors_dir(out_dir) / f"errors_{file_index:06d}.json"
    save_json(p, batch)
