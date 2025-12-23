import argparse
from pathlib import Path

from pipelines.pipeline_1 import run_pipeline
from src.config import build_config, load_simple_yaml


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/config.yaml", help="Path to config yaml")

    # Optional overrides (if provided, override config.yaml)
    ap.add_argument("--input", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--batch-size", type=int, default=None)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--window-size", type=int, default=None)
    ap.add_argument("--timeout", type=int, default=None)
    ap.add_argument("--max-retries", type=int, default=None)
    ap.add_argument("--keep-raw-description", action="store_true")
    ap.add_argument("--checkpoint", default=None)
    args = ap.parse_args()

    cfg_file = Path(args.config)
    base = load_simple_yaml(cfg_file)

    override = {
        "input_path": args.input,
        "out_dir": args.out,
        "batch_size": args.batch_size,
        "workers": args.workers,
        "window_size": args.window_size,
        "timeout_sec": args.timeout,
        "max_retries": args.max_retries,
        "keep_raw_description": True if args.keep_raw_description else None,
        "checkpoint_path": args.checkpoint,
    }

    cfg = build_config(base, override)
    run_pipeline(cfg)


if __name__ == "__main__":
    main()
