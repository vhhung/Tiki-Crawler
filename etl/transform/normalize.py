import html
import re
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple


class DescHTMLExtractor(HTMLParser):
    """
    Convert HTML -> plain text (with reasonable newlines) and extract <img src>.
    """
    BLOCK_NEWLINE_TAGS = {"p", "div", "section", "article", "header", "footer", "tr", "table"}
    LINEBREAK_TAGS = {"br"}
    LIST_ITEM_TAGS = {"li"}

    def __init__(self):
        super().__init__()
        self.parts: List[str] = []
        self.img_urls: List[str] = []

    def _append_text(self, s: str):
        if s:
            self.parts.append(s)

    def _append_nl(self):
        if self.parts and self.parts[-1] == "\n":
            return
        self.parts.append("\n")

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "img":
            for k, v in attrs:
                if k.lower() == "src" and v:
                    self.img_urls.append(v.strip())
                    break

        if tag in self.LINEBREAK_TAGS:
            self._append_nl()
        if tag in self.LIST_ITEM_TAGS:
            self._append_nl()
            self._append_text("- ")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.BLOCK_NEWLINE_TAGS or tag in self.LIST_ITEM_TAGS:
            self._append_nl()

    def handle_data(self, data):
        s = data.strip()
        if not s:
            return
        if self.parts and self.parts[-1] not in ("\n", " "):
            self.parts.append(" ")
        self._append_text(s)

    def get_result(self) -> Tuple[str, List[str]]:
        text = "".join(self.parts)
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
        lines = [ln for ln in lines if ln]
        norm = "\n".join(lines)

        seen = set()
        uniq = []
        for u in self.img_urls:
            if u and u not in seen:
                seen.add(u)
                uniq.append(u)
        return norm, uniq


def normalize_description(description_html: Optional[str]) -> Tuple[str, List[str]]:
    if not description_html:
        return "", []
    raw = html.unescape(description_html)

    parser = DescHTMLExtractor()
    try:
        parser.feed(raw)
        return parser.get_result()
    except Exception:
        # fallback: strip tags rough
        img_urls = re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', raw, flags=re.I)
        text = re.sub(r"<br\s*/?>", "\n", raw, flags=re.I)
        text = re.sub(r"</p\s*>", "\n", text, flags=re.I)
        text = re.sub(r"</li\s*>", "\n", text, flags=re.I)
        text = re.sub(r"<[^>]+>", " ", text)
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
        lines = [ln for ln in lines if ln]
        norm = "\n".join(lines)

        seen = set()
        uniq = []
        for u in img_urls:
            u = u.strip()
            if u and u not in seen:
                seen.add(u)
                uniq.append(u)
        return norm, uniq


def pick_images(product_json: Dict[str, Any], desc_img_urls: List[str]) -> List[str]:
    urls: List[str] = []
    for img in (product_json.get("images") or []):
        if isinstance(img, dict):
            for k in ("large_url", "base_url", "medium_url", "small_url", "thumbnail_url"):
                v = img.get(k)
                if isinstance(v, str) and v.strip():
                    urls.append(v.strip())
                    break

    urls.extend(desc_img_urls)

    seen = set()
    out = []
    for u in urls:
        if u and u not in seen:
            seen.add(u)
            out.append(u)
    return out
