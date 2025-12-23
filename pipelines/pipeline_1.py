import sys
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Tuple

from etl.extract.tiki_fetch import fetch_one, GLOBAL_LIMITER
from etl.load.writer import write_errors_batch, write_products_batch
from src.config import Config
from src.data.id_reader import load_ids
from src.utils.jsonio import load_checkpoint, save_checkpoint


def print_progress(done: int, total: int, ok: int, err: int) -> None:
    msg = f"\rProcessed {done}/{total} | OK={ok} | ERR={err}"
    sys.stdout.write(msg)
    sys.stdout.flush()


def append_jsonl(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def run_pipeline(cfg: Config) -> None:
    ids_all = load_ids(cfg.input_path)
    if not ids_all:
        raise RuntimeError("No product_id loaded from input file.")

    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    (cfg.out_dir / "products").mkdir(parents=True, exist_ok=True)
    (cfg.out_dir / "errors").mkdir(parents=True, exist_ok=True)

    checkpoint_path = cfg.checkpoint_path or (cfg.out_dir / "checkpoint.json")
    ck = load_checkpoint(checkpoint_path)

    start_index = int(ck.get("start_index", 0))
    product_file_index = int(ck.get("product_file_index", 0))
    error_file_index = int(ck.get("error_file_index", 0))

    ids = ids_all[start_index:]
    total_remaining = len(ids)

    live_err_buf: List[Dict] = []
    LIVE_FLUSH_N = 50
    ok_batch: List[Dict] = []
    err_batch: List[Dict] = []

    done = 0
    ok_count = 0
    err_count = 0

    def flush_ok():
        nonlocal ok_batch, product_file_index
        if ok_batch:
            write_products_batch(cfg.out_dir, product_file_index, ok_batch)
            product_file_index += 1
            ok_batch = []

    def flush_err():
        nonlocal err_batch, error_file_index
        if err_batch:
            write_errors_batch(cfg.out_dir, error_file_index, err_batch)
            error_file_index += 1
            err_batch = []

    with ThreadPoolExecutor(max_workers=cfg.workers) as ex:
        offset = 0
        dyn_window_size = cfg.window_size

        while offset < len(ids):
            window = ids[offset: offset + dyn_window_size]

            # Track 429 ratio for this window
            win_done = 0
            win_429 = 0

            futures = {ex.submit(fetch_one, pid, cfg): pid for pid in window}

            for fut in as_completed(futures):
                ok_rec, err_rec = fut.result()
                done += 1
                win_done += 1

                if ok_rec is not None:
                    ok_batch.append(ok_rec)
                    ok_count += 1
                    if len(ok_batch) >= cfg.batch_size:
                        flush_ok()

                if err_rec is not None:
                    # Count 429
                    if err_rec.get("http_status") == 429:
                        win_429 += 1

                    err_batch.append(err_rec)
                    err_count += 1

                    # buffer live errors, flush each 50 records
                    live_err_buf.append(err_rec)
                    if len(live_err_buf) >= LIVE_FLUSH_N:
                        p = cfg.out_dir / "errors" / "errors_live.jsonl"
                        p.parent.mkdir(parents=True, exist_ok=True)
                        with p.open("a", encoding="utf-8") as f:
                            for x in live_err_buf:
                                f.write(json.dumps(x, ensure_ascii=False) + "\n")
                        live_err_buf.clear()

                    if len(err_batch) >= cfg.batch_size:
                        flush_err()

                if done % 200 == 0 or done == total_remaining:
                    print_progress(done, total_remaining, ok_count, err_count)

            # window complete -> safe checkpoint
            start_index += len(window)
            save_checkpoint(checkpoint_path, start_index, product_file_index, error_file_index)
            offset += len(window)

            # === AUTO COOLDOWN / ADAPTIVE WINDOW ===
            if win_done > 0:
                ratio = win_429 / win_done

                # burst control (window)
                if ratio >= 0.50:
                    dyn_window_size = max(10, min(dyn_window_size // 2, cfg.workers * 2))
                    time.sleep(180)
                elif ratio >= 0.20:
                    dyn_window_size = max(20, min(dyn_window_size // 2, cfg.workers * 4))
                    time.sleep(60)
                elif ratio <= 0.02 and dyn_window_size < cfg.window_size:
                    dyn_window_size = min(cfg.window_size, dyn_window_size + max(10, cfg.workers))

                # adaptive global rate (rps)
                cur = GLOBAL_LIMITER.get_rate()
                if ratio >= 0.20:
                    GLOBAL_LIMITER.set_rate(max(1.0, cur * 0.7))
                elif ratio >= 0.05:
                    GLOBAL_LIMITER.set_rate(max(1.0, cur * 0.85))
                else:
                    GLOBAL_LIMITER.set_rate(min(30.0, cur + 0.5))

    flush_ok()
    flush_err()

    print_progress(done, total_remaining, ok_count, err_count)
    if live_err_buf:
        p = cfg.out_dir / "errors" / "errors_live.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            for x in live_err_buf:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
    print("\nDone.")
    print(f"Output dir: {cfg.out_dir}")
