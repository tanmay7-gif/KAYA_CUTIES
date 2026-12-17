import csv
import io
import re
import time
from dataclasses import dataclass
from urllib.parse import urlparse
import requests

from config import (
    OCR_MAX_CHARS,
    OLLAMA_HOST,
    OLLAMA_MODEL,
    OLLAMA_NUM_CTX,
    OLLAMA_NUM_PREDICT,
    OLLAMA_NUM_THREAD,
    OLLAMA_TIMEOUT_SEC,
)
from ocr import OcrBox


@dataclass
class LlmSuggestion:
    task_type: str
    title: str
    explanation: str
    payload: str  # command, CSV text, or reply draft
    suggested_name: str
    llm_ms: float
    raw_response: str


def _assert_loopback(url: str) -> None:
    parsed = urlparse(url)
    if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError(
            f"Refusing non-local Ollama URL '{url}'. Only loopback addresses are allowed."
        )


def boxes_to_csv(boxes: list[OcrBox]) -> tuple[str, int, int]:
    """Deterministically reconstruct a table from 2D OCR bounding boxes (< 2 ms)."""
    if not boxes:
        return "", 0, 0

    sorted_boxes = sorted(boxes, key=lambda b: (b.cy, b.x1))
    rows: list[list[OcrBox]] = []
    for box in sorted_boxes:
        placed = False
        for row in rows:
            avg_y = sum(b.cy for b in row) / len(row)
            tol = max(10.0, row[0].height * 0.65)
            if abs(box.cy - avg_y) <= tol:
                row.append(box)
                placed = True
                break
        if not placed:
            rows.append([box])

    multi_rows = [sorted(r, key=lambda b: b.x1) for r in rows if len(r) >= 2]
    target_rows = multi_rows if len(multi_rows) >= 2 else [sorted(r, key=lambda b: b.x1) for r in rows]
    if not target_rows:
        return "", 0, 0

    x_centers = sorted(b.x1 for r in target_rows for b in r)
    col_anchors: list[float] = []
    avg_char_w = 12.0
    for x in x_centers:
        if not col_anchors or abs(x - col_anchors[-1]) > max(28.0, avg_char_w * 2.5):
            col_anchors.append(x)
        else:
            col_anchors[-1] = (col_anchors[-1] + x) * 0.5

    num_cols = max(len(col_anchors), max(len(r) for r in target_rows))
    grid: list[list[str]] = []
    for r in target_rows:
        row_cells = [""] * num_cols
        for cell in r:
            col_idx = min(range(len(col_anchors)), key=lambda i: abs(cell.x1 - col_anchors[i]))
            if row_cells[col_idx]:
                row_cells[col_idx] += " " + cell.text
            else:
                row_cells[col_idx] = cell.text
        grid.append(row_cells)

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerows(grid)
    return buf.getvalue().strip(), len(grid), num_cols


class LocalLlmClient:
    """Stage 4: Local-only Ollama HTTP client pinned in memory with fixed context options."""

    def __init__(self, host: str = OLLAMA_HOST, model: str = OLLAMA_MODEL) -> None:
        _assert_loopback(host)
        self.host = host.rstrip("/")
        self.model = model
        self._session = requests.Session()

    def is_available(self) -> bool:
        try:
            resp = self._session.get(f"{self.host}/api/tags", timeout=1.5)
            return resp.status_code == 200
        except requests.RequestException:
            return False

    def warmup(self) -> float:
        t0 = time.perf_counter()
        # Use identical num_ctx and num_thread as real calls so Ollama never reloads KV cache
        self._generate("Hi", num_predict=1, raw=True)
        return (time.perf_counter() - t0) * 1000

    def _generate(
        self,
        prompt: str,
        num_predict: int = OLLAMA_NUM_PREDICT,
        stop: list[str] | None = None,
        raw: bool = True,
    ) -> str:
        options: dict = {
            "temperature": 0.0,
            "num_ctx": OLLAMA_NUM_CTX,
            "num_predict": num_predict,
            "num_thread": OLLAMA_NUM_THREAD,
        }
        if stop:
            options["stop"] = stop

        payload = {
            "model": self.model,
            "prompt": prompt,
            "raw": raw,
            "stream": False,
            "keep_alive": -1,
            "options": options,
        }
        resp = self._session.post(
            f"{self.host}/api/generate",
            json=payload,
            timeout=OLLAMA_TIMEOUT_SEC,
        )
        resp.raise_for_status()
        return str(resp.json().get("response", "")).strip()

    @staticmethod
    def _extract_error_snippet(ocr_text: str) -> str:
        lines = [ln.strip() for ln in ocr_text.splitlines() if ln.strip()]
        keywords = ("error", "exception", "not recognized", "not found", "traceback", "fatal", "failed")
        for idx in range(len(lines) - 1, -1, -1):
            low = lines[idx].lower()
            if any(k in low for k in keywords):
                start = max(0, idx - 1)
                return "\n".join(lines[start : idx + 2])[:220]
        return "\n".join(lines[-3:])[:220]

    @staticmethod
    def _extract_message_snippet(ocr_text: str) -> str:
        lines = [
            ln.strip()
            for ln in ocr_text.splitlines()
            if ln.strip() and "type a message" not in ln.lower()
        ]
        return " ".join(lines)[:240]

    @staticmethod
    def _slug_from_title(win_title: str) -> str:
        stem = win_title.split(" - ")[0].replace(".pdf", "").strip()
        slug = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_")
        return slug[:36] or "extracted_table"

    @staticmethod
    def _clean_command(raw: str) -> str:
        cleaned = raw.strip().strip("`")
        for prefix in ("powershell", "bash", "sh", "cmd", "Fix command:"):
            if cleaned.lower().startswith(prefix.lower()):
                cleaned = cleaned[len(prefix) :].strip()
        return cleaned.splitlines()[0].strip().strip("`") if cleaned else ""

    def suggest(
        self,
        task_type: str,
        window_info: dict,
        ocr_text: str,
        ocr_boxes: list[OcrBox],
    ) -> LlmSuggestion:
        t0 = time.perf_counter()
        win_title = window_info.get("title", "")

        if task_type == "terminal_error":
            snippet = self._extract_error_snippet(ocr_text)
            prompt = (
                "Error: No module named requests\n"
                "Fix command: pip install requests\n\n"
                f"Error: {snippet}\n"
                "Fix command: "
            )
            raw = self._generate(prompt, num_predict=10, stop=["\n"], raw=True)
            command = self._clean_command(raw)
            llm_ms = (time.perf_counter() - t0) * 1000
            return LlmSuggestion(
                task_type=task_type,
                title="Terminal Error Fix",
                explanation="Suggested single-line command fix from terminal error.",
                payload=command,
                suggested_name="fix_command",
                llm_ms=llm_ms,
                raw_response=raw,
            )

        if task_type == "pdf_table":
            csv_text, n_rows, n_cols = boxes_to_csv(ocr_boxes)
            fname = self._slug_from_title(win_title)
            if csv_text and n_rows >= 2 and n_cols >= 2:
                llm_ms = (time.perf_counter() - t0) * 1000
                return LlmSuggestion(
                    task_type=task_type,
                    title="PDF Table -> CSV",
                    explanation=f"Extracted {n_rows} rows x {n_cols} columns from active PDF/table.",
                    payload=csv_text,
                    suggested_name=fname,
                    llm_ms=llm_ms,
                    raw_response="deterministic_2d_table",
                )

            prompt = (
                "Convert this table text to CSV.\n"
                f"Text:\n{ocr_text[:300]}\n"
                "CSV:\n"
            )
            raw = self._generate(prompt, num_predict=28, raw=True)
            llm_ms = (time.perf_counter() - t0) * 1000
            return LlmSuggestion(
                task_type=task_type,
                title="PDF Table -> CSV",
                explanation="Converted table text to CSV via local LLM.",
                payload=raw or ocr_text[:OCR_MAX_CHARS],
                suggested_name=fname,
                llm_ms=llm_ms,
                raw_response=raw,
            )

        if task_type == "reply_draft":
            snippet = self._extract_message_snippet(ocr_text)
            prompt = (
                "Message: Are we still on for 3pm? Send slides.\n"
                "Reply: Yes, 3pm works! I will send the slides shortly.\n\n"
                f"Message: {snippet}\n"
                "Reply: "
            )
            raw = self._generate(prompt, num_predict=18, stop=["\n"], raw=True)
            reply = raw.strip().strip('"')
            llm_ms = (time.perf_counter() - t0) * 1000
            return LlmSuggestion(
                task_type=task_type,
                title="Reply Draft",
                explanation="Concise reply draft ready to copy and paste.",
                payload=reply,
                suggested_name="reply_draft",
                llm_ms=llm_ms,
                raw_response=raw,
            )

        clipped = ocr_text[:200]
        prompt = (
            "Screen: Error: pip not found\nAction: Install Python and add pip to PATH.\n\n"
            f"Screen: {clipped}\nAction: "
        )
        raw = self._generate(prompt, num_predict=16, stop=["\n"], raw=True)
        llm_ms = (time.perf_counter() - t0) * 1000
        return LlmSuggestion(
            task_type="general_assist",
            title="Screen Assistant",
            explanation="Suggested next step for active window.",
            payload=raw.strip(),
            suggested_name="assistant_note",
            llm_ms=llm_ms,
            raw_response=raw,
        )
