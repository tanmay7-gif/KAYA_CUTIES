from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
EXPORTS_DIR = BASE_DIR / "exports"
LOGS_DIR = BASE_DIR / "logs"

# Global shortcut key (pynput GlobalHotKeys syntax)
HOTKEY = "<ctrl>+<shift>+<space>"

# OCR tuning:
# "winocr" uses Windows' built-in offline WinRT OCR (~140-350 ms on CPU)
# "rapidocr" uses bundled ONNX models (~2.5-3.4 s on CPU, cross-platform fallback)
OCR_BACKEND = "winocr"
OCR_MAX_SIDE = 1440
OCR_MAX_CHARS = 480

# Local Ollama settings (loopback only — never leaves this laptop)
OLLAMA_HOST = "http://127.0.0.1:11434"
OLLAMA_MODEL = "qwen2.5:0.5b"
OLLAMA_NUM_CTX = 256
OLLAMA_NUM_PREDICT = 28
OLLAMA_NUM_THREAD = 4  # Match physical CPU cores for fastest AVX2 CPU inference
OLLAMA_TIMEOUT_SEC = 10.0

# Target latency budget from problem statement
TARGET_BUDGET_MS = 1500.0
