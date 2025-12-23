import json
import time
import random
import threading
from typing import Any, Dict, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from etl.transform.normalize import normalize_description, pick_images
from src.config import Config
from src.utils.jsonio import now_iso

TIKI_DETAIL_URL = "https://api.tiki.vn/product-detail/api/v1/products/{product_id}"

DEFAULT_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
    "Connection": "keep-alive",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36",
    "Referer": "https://tiki.vn/",
    "Origin": "https://tiki.vn",
}


def make_error(
    product_id: int,
    url: str,
    error_type: str,
    message: str,
    http_status: Optional[int] = None,
    attempts: int = 0,
    retry_after: Optional[str] = None,
    response_snippet: Optional[str] = None,
) -> Dict[str, Any]:
    if response_snippet and len(response_snippet) > 500:
        response_snippet = response_snippet[:500]
    return {
        "product_id": product_id,
        "http_status": http_status,
        "error_type": error_type,
        "message": message,
    }


class RateLimiter:
    """
    Token bucket rate limiter shared across ALL threads.
    rate: tokens per second (requests/sec)
    capacity: max burst tokens
    """
    def __init__(self, rate: float, capacity: float):
        self.rate = float(rate)
        self.capacity = float(capacity)
        self.tokens = float(capacity)
        self.updated = time.monotonic()
        self.lock = threading.Lock()

    def set_rate(self, new_rate: float) -> None:
        with self.lock:
            self.rate = max(0.1, float(new_rate))

    def get_rate(self) -> float:
        with self.lock:
            return float(self.rate)

    def acquire(self) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                elapsed = now - self.updated
                self.updated = now

                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)

                if self.tokens >= 1.0:
                    self.tokens -= 1.0
                    return

                need = (1.0 - self.tokens) / self.rate

            time.sleep(min(0.5, max(0.01, need)))


# START conservative; you can tune later
GLOBAL_LIMITER = RateLimiter(rate=12.0, capacity=15.0)



def fetch_one(product_id: int, cfg: Config) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    url = TIKI_DETAIL_URL.format(product_id=product_id)
    backoff = 0.6
    last_status: Optional[int] = None
    last_retry_after: Optional[str] = None
    last_snippet: Optional[str] = None

    for attempt in range(1, cfg.max_retries + 2):
        try:
            GLOBAL_LIMITER.acquire()
            req = Request(url, headers=DEFAULT_HEADERS, method="GET")
            with urlopen(req, timeout=cfg.timeout_sec) as resp:
                status = getattr(resp, "status", None)
                last_status = status
                last_retry_after = resp.headers.get("Retry-After")
                body = resp.read()

                try:
                    txt = body.decode("utf-8", errors="ignore")
                    last_snippet = txt.strip() if txt else None
                except Exception:
                    last_snippet = None

                if status != 200:
                    if status == 429:
                        wait_s = float(last_retry_after) if (last_retry_after and last_retry_after.isdigit()) else min(
                            30.0, backoff)
                        time.sleep(wait_s)
                        backoff = min(30.0, backoff * 1.8)
                        continue
                    if status and 500 <= status <= 599:
                        time.sleep(backoff)
                        backoff = min(30.0, backoff * 1.8)
                        continue
                    if status == 404:
                        return None, make_error(
                            product_id, url, "not_found", "HTTP 404 - product không tồn tại/ẩn",
                            http_status=status, attempts=attempt, response_snippet=last_snippet
                        )
                    return None, make_error(
                        product_id, url, "http_error", f"HTTP {status}",
                        http_status=status, attempts=attempt, response_snippet=last_snippet
                    )

                try:
                    data = json.loads(body.decode("utf-8", errors="replace"))
                except Exception as e:
                    return None, make_error(
                        product_id, url, "json_parse_error", f"{type(e).__name__}: {e}",
                        http_status=last_status, attempts=attempt, response_snippet=last_snippet
                    )

                desc_norm, desc_imgs = normalize_description(data.get("description"))
                images = pick_images(data, desc_imgs)

                out = {
                    "id": data.get("id", product_id),
                    "name": data.get("name"),
                    "url_key": data.get("url_key"),
                    "price": data.get("price"),
                    "description": desc_norm,
                    "images": images,
                }
                if cfg.keep_raw_description:
                    out["description_raw_html"] = data.get("description")

                return out, None

        except HTTPError as e:
            last_status = getattr(e, "code", None)
            try:
                last_retry_after = e.headers.get("Retry-After") if e.headers else None
            except Exception:
                last_retry_after = None
            try:
                b = e.read()
                last_snippet = b.decode("utf-8", errors="ignore").strip() if b else None
            except Exception:
                last_snippet = None

            if last_status == 404:
                return None, make_error(product_id, url, "not_found", "HTTP 404 - product không tồn tại/ẩn",
                                        http_status=last_status, attempts=attempt, response_snippet=last_snippet)

            if last_status == 429:
                wait_s = float(last_retry_after) if (last_retry_after and last_retry_after.isdigit()) else min(30.0,
                                                                                                               backoff)
                time.sleep(wait_s)
                backoff = min(30.0, backoff * 1.8)
                continue

            if last_status and 500 <= last_status <= 599:
                time.sleep(backoff)
                backoff = min(30.0, backoff * 1.8)
                continue

            return None, make_error(product_id, url, "http_error", f"HTTP {last_status}",
                                    http_status=last_status, attempts=attempt, retry_after=last_retry_after,
                                    response_snippet=last_snippet)

        except URLError as e:
            if attempt >= cfg.max_retries + 1:
                return None, make_error(product_id, url, "network_error", f"URLError: {e}",
                                        http_status=last_status, attempts=attempt, retry_after=last_retry_after,
                                        response_snippet=last_snippet)
            time.sleep(backoff)
            backoff = min(30.0, backoff * 1.8)

        except Exception as e:
            if attempt >= cfg.max_retries + 1:
                return None, make_error(product_id, url, "unexpected_error", f"{type(e).__name__}: {e}",
                                        http_status=last_status, attempts=attempt, retry_after=last_retry_after,
                                        response_snippet=last_snippet)
            time.sleep(backoff)
            backoff = min(30.0, backoff * 1.8)

    return None, make_error(product_id, url, "retry_exhausted", "Hết số lần retry",
                            http_status=last_status, attempts=cfg.max_retries + 1,
                            retry_after=last_retry_after, response_snippet=last_snippet)
