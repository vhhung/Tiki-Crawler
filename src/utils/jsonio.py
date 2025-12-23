import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

try:
    import orjson  # type: ignore
except Exception:
    orjson = None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def dump_json_bytes(obj: Any) -> bytes:
    if orjson is not None:
        return orjson.dumps(obj, option=orjson.OPT_INDENT_2)
    return json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(dump_json_bytes(data))
    tmp.replace(path)


def load_checkpoint(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"start_index": 0, "product_file_index": 0, "error_file_index": 0}
    try:
        obj = json.loads(path.read_text("utf-8"))
        if not isinstance(obj, dict):
            return {"start_index": 0, "product_file_index": 0, "error_file_index": 0}
        obj.setdefault("start_index", 0)
        obj.setdefault("product_file_index", 0)
        obj.setdefault("error_file_index", 0)
        return obj
    except Exception:
        return {"start_index": 0, "product_file_index": 0, "error_file_index": 0}


def save_checkpoint(path: Path, start_index: int, product_file_index: int, error_file_index: int) -> None:
    save_json(
        path,
        {
            "start_index": start_index,
            "product_file_index": product_file_index,
            "error_file_index": error_file_index,
            "updated_at": now_iso(),
        },
    )
