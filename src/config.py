from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

@dataclass
class Config:
    input_path: Path
    out_dir: Path
    batch_size: int = 1000
    workers: int = 60
    window_size: int = 600
    timeout_sec: int = 25
    max_retries: int = 6
    keep_raw_description: bool = False
    checkpoint_path: Optional[Path] = None


def _parse_scalar(v: str):
    s = v.strip()
    if not s:
        return ""
    if s.lower() in ("true", "false"):
        return s.lower() == "true"
    # int
    if s.isdigit():
        return int(s)
    # float
    try:
        if "." in s:
            return float(s)
    except Exception:
        pass
    # quoted string
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    return s


def load_simple_yaml(path: Path) -> Dict[str, Any]:
    """
    Minimal YAML reader for 'key: value' lines (no nesting/list).
    Enough for config.yaml in this project.
    """
    data: Dict[str, Any] = {}
    if not path.exists():
        return data
    for raw in path.read_text("utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        data[k.strip()] = _parse_scalar(v)
    return data


def build_config(cfg_dict: Dict[str, Any], override: Dict[str, Any]) -> Config:
    # merge override on top of cfg_dict
    merged = dict(cfg_dict)
    merged.update({k: v for k, v in override.items() if v is not None})

    if "input_path" not in merged or "out_dir" not in merged:
        raise ValueError("Missing required config: input_path and out_dir")

    cp = merged.get("checkpoint_path")
    return Config(
        input_path=Path(str(merged["input_path"])),
        out_dir=Path(str(merged["out_dir"])),
        batch_size=int(merged.get("batch_size", 1000)),
        workers=int(merged.get("workers", 60)),
        window_size=int(merged.get("window_size", 600)),
        timeout_sec=int(merged.get("timeout_sec", 25)),
        max_retries=int(merged.get("max_retries", 6)),
        keep_raw_description=bool(merged.get("keep_raw_description", False)),
        checkpoint_path=Path(str(cp)) if cp else None,
    )
