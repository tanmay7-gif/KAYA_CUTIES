import time
from dataclasses import dataclass
import cv2
import numpy as np
from PIL import Image
from config import OCR_BACKEND, OCR_MAX_SIDE


@dataclass
class OcrBox:
    text: str
    score: float
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def cx(self) -> float:
        return (self.x1 + self.x2) * 0.5

    @property
    def cy(self) -> float:
        return (self.y1 + self.y2) * 0.5

    @property
    def height(self) -> float:
        return max(1.0, self.y2 - self.y1)


class OcrEngine:
    """Stage 2: Offline OCR with fast Windows WinRT backend ('winocr') and ONNX fallback."""

    def __init__(self, backend: str = OCR_BACKEND, max_side: int = OCR_MAX_SIDE) -> None:
        self._backend = backend
        self._max_side = max_side
        self._rapid_engine = None
        self._winocr = None

        if self._backend == "winocr":
            import winocr

            self._winocr = winocr
            # Warm up WinRT OCR engine once at startup so first hotkey is fast
            blank = Image.new("RGB", (64, 32), color=(255, 255, 255))
            self._winocr.recognize_pil_sync(blank)
        else:
            from rapidocr_onnxruntime import RapidOCR

            self._rapid_engine = RapidOCR()

    def _downscale_if_needed(self, img_bgr: np.ndarray) -> np.ndarray:
        if self._max_side <= 0:
            return img_bgr
        h, w = img_bgr.shape[:2]
        longest = max(h, w)
        if longest <= self._max_side:
            return img_bgr
        scale = self._max_side / float(longest)
        new_w = max(1, int(w * scale))
        new_h = max(1, int(h * scale))
        return cv2.resize(img_bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)

    @staticmethod
    def _split_line_words_into_cells(words: list[dict]) -> list[OcrBox]:
        """Split a single WinOCR line into separate table cells when wide horizontal gaps appear."""
        if not words:
            return []
        cells: list[list[dict]] = [[words[0]]]
        for w in words[1:]:
            prev = cells[-1][-1]
            prev_r = prev["bounding_rect"]
            cur_r = w["bounding_rect"]
            prev_right = prev_r["x"] + prev_r["width"]
            gap = cur_r["x"] - prev_right
            avg_h = max(10.0, (prev_r["height"] + cur_r["height"]) * 0.5)
            if gap > avg_h * 1.4:
                cells.append([w])
            else:
                cells[-1].append(w)

        boxes: list[OcrBox] = []
        for group in cells:
            text = " ".join(item["text"] for item in group if item.get("text")).strip()
            if not text:
                continue
            x1 = min(item["bounding_rect"]["x"] for item in group)
            y1 = min(item["bounding_rect"]["y"] for item in group)
            x2 = max(item["bounding_rect"]["x"] + item["bounding_rect"]["width"] for item in group)
            y2 = max(item["bounding_rect"]["y"] + item["bounding_rect"]["height"] for item in group)
            boxes.append(OcrBox(text=text, score=1.0, x1=float(x1), y1=float(y1), x2=float(x2), y2=float(y2)))
        return boxes

    def _extract_winocr(self, prepared_bgr: np.ndarray) -> tuple[str, list[OcrBox]]:
        pil_rgb = Image.fromarray(prepared_bgr[:, :, ::-1])
        res = self._winocr.recognize_pil_sync(pil_rgb)
        boxes: list[OcrBox] = []
        lines: list[str] = []
        for line in res.get("lines", []):
            line_text = (line.get("text") or "").strip()
            if line_text:
                lines.append(line_text)
            words = line.get("words") or []
            if words:
                boxes.extend(self._split_line_words_into_cells(words))
        return "\n".join(lines), boxes

    def _extract_rapidocr(self, prepared_bgr: np.ndarray) -> tuple[str, list[OcrBox]]:
        try:
            result, _ = self._rapid_engine(prepared_bgr, use_cls=False)
        except TypeError:
            result, _ = self._rapid_engine(prepared_bgr)
        if not result:
            return "", []
        boxes: list[OcrBox] = []
        lines: list[str] = []
        for item in result:
            if len(item) < 2 or not item[1]:
                continue
            pts = item[0]
            text = str(item[1]).strip()
            score = float(item[2]) if len(item) >= 3 else 1.0
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            boxes.append(
                OcrBox(
                    text=text,
                    score=score,
                    x1=float(min(xs)),
                    y1=float(min(ys)),
                    x2=float(max(xs)),
                    y2=float(max(ys)),
                )
            )
            lines.append(text)
        return "\n".join(lines), boxes

    def extract(self, img_bgr: np.ndarray) -> tuple[str, list[OcrBox], float]:
        t0 = time.perf_counter()
        prepared = self._downscale_if_needed(img_bgr)
        if self._backend == "winocr":
            text, boxes = self._extract_winocr(prepared)
        else:
            text, boxes = self._extract_rapidocr(prepared)
        ocr_ms = (time.perf_counter() - t0) * 1000
        return text, boxes, ocr_ms
