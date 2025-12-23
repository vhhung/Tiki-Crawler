import csv
import json
import re
from pathlib import Path
from typing import List

try:
    import openpyxl  # type: ignore
except Exception:
    openpyxl = None


def load_ids(input_path: Path) -> List[int]:
    suffix = input_path.suffix.lower()

    if suffix == ".txt":
        ids: List[int] = []
        for line in input_path.read_text("utf-8", errors="ignore").splitlines():
            m = re.search(r"\d+", line.strip())
            if m:
                ids.append(int(m.group(0)))
        return ids

    if suffix == ".csv":
        ids: List[int] = []
        with input_path.open("r", encoding="utf-8", errors="ignore", newline="") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames:
                lower = [c.lower() for c in reader.fieldnames]
                key = None
                for cand in ("product_id", "id"):
                    if cand in lower:
                        key = reader.fieldnames[lower.index(cand)]
                        break

                for row in reader:
                    if key and row.get(key):
                        m = re.search(r"\d+", str(row[key]))
                        if m:
                            ids.append(int(m.group(0)))
                    else:
                        for v in row.values():
                            if v is None:
                                continue
                            m = re.search(r"\d+", str(v))
                            if m:
                                ids.append(int(m.group(0)))
                                break
        return ids

    if suffix == ".json":
        obj = json.loads(input_path.read_text("utf-8"))
        ids: List[int] = []
        if isinstance(obj, list):
            for item in obj:
                if isinstance(item, int):
                    ids.append(item)
                elif isinstance(item, str):
                    m = re.search(r"\d+", item)
                    if m:
                        ids.append(int(m.group(0)))
                elif isinstance(item, dict):
                    for k in ("product_id", "id"):
                        if k in item and item[k] is not None:
                            m = re.search(r"\d+", str(item[k]))
                            if m:
                                ids.append(int(m.group(0)))
                                break
        return ids

    if suffix == ".xlsx":
        if openpyxl is None:
            raise RuntimeError("Missing openpyxl. Install: pip install openpyxl")
        wb = openpyxl.load_workbook(input_path, read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]

        rows = ws.iter_rows(values_only=True)
        header = next(rows, None)
        if not header:
            return []

        header_lower = [str(x).strip().lower() if x is not None else "" for x in header]
        col_idx = header_lower.index("product_id") if "product_id" in header_lower else (
            header_lower.index("id") if "id" in header_lower else 0
        )

        ids: List[int] = []
        for r in rows:
            if not r or col_idx >= len(r):
                continue
            v = r[col_idx]
            if v is None:
                continue
            m = re.search(r"\d+", str(v))
            if m:
                ids.append(int(m.group(0)))
        return ids

    raise ValueError(f"Unsupported input format: {suffix}")
