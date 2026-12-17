import json
import threading
import time
from datetime import datetime, timezone
from pynput import keyboard

from actions import execute_approved_action
from capture import WindowCapturer
from classifier import classify_screen
from config import HOTKEY, LOGS_DIR, OLLAMA_MODEL, TARGET_BUDGET_MS
from llm import LocalLlmClient
from ocr import OcrEngine
from popup import show_approval_popup


def log_timing(record: dict) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / "timings.jsonl"
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def handle_hotkey(
    capturer: WindowCapturer,
    ocr: OcrEngine,
    llm: LocalLlmClient,
    show_popup: bool = True,
) -> None:
    t_start = time.perf_counter()

    try:
        img_bgr, win_info, capture_ms = capturer.capture_active_window()
    except Exception as exc:
        print(f"\n[Capture error] {exc}")
        return

    ocr_text, ocr_boxes, ocr_ms = ocr.extract(img_bgr)
    cls = classify_screen(win_info, ocr_text, ocr_boxes)
    suggestion = llm.suggest(cls.task_type, win_info, ocr_text, ocr_boxes)

    pipeline_ms = (time.perf_counter() - t_start) * 1000
    timings = {
        "capture_ms": round(capture_ms, 1),
        "ocr_ms": round(ocr_ms, 1),
        "classify_ms": round(cls.classify_ms, 2),
        "llm_ms": round(suggestion.llm_ms, 1),
        "total_ms": round(pipeline_ms, 1),
    }

    print("\n" + "=" * 68)
    print(f"Window  : {win_info['title']} ({win_info['process']})")
    print(f"Task    : {cls.task_type} (conf={cls.confidence:.2f}; {cls.reason})")
    print(
        f"Timings : Capture {timings['capture_ms']} ms | OCR {timings['ocr_ms']} ms | "
        f"Classify {timings['classify_ms']} ms | LLM {timings['llm_ms']} ms | "
        f"TOTAL {timings['total_ms']} ms"
    )
    if pipeline_ms > TARGET_BUDGET_MS:
        print(f"WARNING : Exceeded {TARGET_BUDGET_MS:.0f} ms target budget.")
    print("-" * 68)
    print(suggestion.payload)
    print("=" * 68)

    approved = False
    edited_text = suggestion.payload
    popup_ms = 0.0
    if show_popup:
        approved, edited_text, popup_ms = show_approval_popup(suggestion, win_info, timings)

    if approved:
        outcome = execute_approved_action(
            cls.task_type,
            edited_text,
            suggested_name=suggestion.suggested_name,
        )
        print(f"[APPROVED] {outcome.summary}")
        if outcome.output:
            print(f"[Command output]\n{outcome.output[:600]}")
    else:
        print("[REJECTED] User cancelled; no command run or file changed.")

    log_timing(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "task_type": cls.task_type,
            "process": win_info["process"],
            "resolution": f"{win_info['width']}x{win_info['height']}",
            **timings,
            "popup_init_ms": round(popup_ms, 1),
            "approved": approved,
        }
    )


def main() -> None:
    print("Initializing Private Screen Helper (100% local)...")
    t0 = time.perf_counter()
    capturer = WindowCapturer()
    ocr = OcrEngine()
    llm = LocalLlmClient()

    if not llm.is_available():
        print("ERROR: Ollama is not running on http://127.0.0.1:11434.")
        print("Start Ollama first (`ollama serve`) and ensure model is pulled:")
        print(f"  ollama pull {OLLAMA_MODEL}")
        return

    warm_ms = llm.warmup()
    print(
        f"Ready in {(time.perf_counter() - t0):.2f}s "
        f"(Ollama '{OLLAMA_MODEL}' warmed in {warm_ms:.0f} ms)."
    )
    print("Press Ctrl+Shift+Space on any window. Press Ctrl+C here to exit.")

    trigger = threading.Event()
    listener = keyboard.GlobalHotKeys({HOTKEY: trigger.set})
    listener.start()

    try:
        while True:
            if not trigger.wait(timeout=0.2):
                continue
            trigger.clear()
            handle_hotkey(capturer, ocr, llm, show_popup=True)
    except KeyboardInterrupt:
        print("\nExiting.")
    finally:
        listener.stop()


if __name__ == "__main__":
    main()
