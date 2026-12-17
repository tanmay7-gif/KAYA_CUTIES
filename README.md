# Kaya Hackathon (PS4) — Private Local Screen Helper

A 100% local, zero-network AI screen assistant that captures your active window on a global hotkey (`Ctrl+Shift+Space`), understands what you are doing, proposes a targeted action, and requires explicit **Approve / Reject** confirmation before running any command or writing any file.

## Architecture (1 File = 1 Stage)
1. **`capture.py`** — Win32 (`ctypes` + `psutil`) active window metadata + DPI-aware `mss` screenshot capture.
2. **`ocr.py`** — Local ONNX OCR (`rapidocr-onnxruntime`) pre-loaded in RAM, with downscaling for low-latency CPU execution.
3. **`classifier.py`** — Deterministic rule-based task router (`terminal_error`, `pdf_table`, `reply_draft`, `general_assist`).
4. **`llm.py`** — Local-only Ollama HTTP client pinned to `127.0.0.1:11434` (`keep_alive: -1`) + deterministic 2D bounding-box CSV table extractor.
5. **`popup.py`** — Always-on-top Tkinter **Approve / Reject** gate showing editable output, timing breakdown, and `0 bytes` network badge.
6. **`actions.py`** — Executes only approved actions (PowerShell command execution + clipboard copy, CSV export in `exports/`, or reply draft copied to clipboard).
7. **`main.py`** — Global hotkey listener (`Ctrl+Shift+Space`), pipeline runner, and JSONL timing logger.
8. **`benchmark_and_offline_proof.py`** — End-to-end 3-app benchmark + runtime socket-hook & OS TCP connection audit proving zero external network traffic.

## Quick Start
```powershell
.\.venv\Scripts\Activate.ps1
python main.py
```

Run the 3-app benchmark & zero-network audit:
```powershell
python benchmark_and_offline_proof.py
```
