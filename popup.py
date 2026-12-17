import time
import tkinter as tk
from tkinter import scrolledtext
from config import TARGET_BUDGET_MS
from llm import LlmSuggestion


def show_approval_popup(
    suggestion: LlmSuggestion,
    window_info: dict,
    timings: dict[str, float],
) -> tuple[bool, str, float]:
    """Stage 5: Mandatory Approve / Reject popup before any command or file write."""
    t0 = time.perf_counter()
    decision = {"approved": False, "text": suggestion.payload}

    root = tk.Tk()
    root.title("Kaya Local Screen Helper — Approval Required")
    root.attributes("-topmost", True)
    root.configure(bg="#141821")
    root.geometry("680x440+120+100")
    root.minsize(560, 360)

    total_ms = timings.get("total_ms", 0.0)
    budget_color = "#22c55e" if total_ms <= TARGET_BUDGET_MS else "#f59e0b"

    # Header bar
    header = tk.Frame(root, bg="#1e2433", padx=14, pady=10)
    header.pack(fill=tk.X)

    tk.Label(
        header,
        text=f"  {suggestion.title.upper()}  ",
        bg="#2563eb",
        fg="#ffffff",
        font=("Segoe UI", 9, "bold"),
        padx=6,
        pady=2,
    ).pack(side=tk.LEFT)

    tk.Label(
        header,
        text=f"  {window_info.get('process', '')} — {window_info.get('title', '')[:46]}",
        bg="#1e2433",
        fg="#cbd5e1",
        font=("Segoe UI", 9),
    ).pack(side=tk.LEFT, padx=(6, 0))

    tk.Label(
        header,
        text=f"{total_ms:.0f} ms",
        bg="#1e2433",
        fg=budget_color,
        font=("Segoe UI", 10, "bold"),
    ).pack(side=tk.RIGHT)

    # Timing breakdown strip
    timing_bar = tk.Label(
        root,
        text=(
            f"Capture: {timings.get('capture_ms', 0):.0f} ms  |  "
            f"OCR: {timings.get('ocr_ms', 0):.0f} ms  |  "
            f"Classify: {timings.get('classify_ms', 0):.1f} ms  |  "
            f"Local LLM: {timings.get('llm_ms', 0):.0f} ms  |  "
            f"Network: 0 bytes (100% offline)"
        ),
        bg="#141821",
        fg="#94a3b8",
        font=("Consolas", 8),
        anchor="w",
        padx=14,
        pady=6,
    )
    timing_bar.pack(fill=tk.X)

    # Explanation
    tk.Label(
        root,
        text=suggestion.explanation,
        bg="#141821",
        fg="#e2e8f0",
        font=("Segoe UI", 10),
        wraplength=640,
        justify=tk.LEFT,
        anchor="w",
        padx=14,
    ).pack(fill=tk.X, pady=(0, 6))

    action_hint = {
        "terminal_error": "Proposed command (runs in PowerShell + copied to clipboard if approved):",
        "pdf_table": "Extracted CSV preview (saved to exports/ + copied to clipboard if approved):",
        "reply_draft": "Drafted reply (copied to clipboard for pasting if approved):",
    }.get(suggestion.task_type, "Suggested output (copied to clipboard if approved):")

    tk.Label(
        root,
        text=action_hint,
        bg="#141821",
        fg="#93c5fd",
        font=("Segoe UI", 9, "bold"),
        anchor="w",
        padx=14,
    ).pack(fill=tk.X)

    editor = scrolledtext.ScrolledText(
        root,
        wrap=tk.WORD,
        bg="#0f131a",
        fg="#f8fafc",
        insertbackground="#f8fafc",
        font=("Consolas", 10),
        relief=tk.FLAT,
        padx=10,
        pady=8,
        height=10,
    )
    editor.pack(fill=tk.BOTH, expand=True, padx=14, pady=8)
    editor.insert("1.0", suggestion.payload)
    editor.focus_set()

    # Approve / Reject controls
    footer = tk.Frame(root, bg="#141821", padx=14, pady=10)
    footer.pack(fill=tk.X)

    def on_approve(_event=None) -> None:
        decision["approved"] = True
        decision["text"] = editor.get("1.0", tk.END).strip()
        root.destroy()

    def on_reject(_event=None) -> None:
        decision["approved"] = False
        root.destroy()

    tk.Button(
        footer,
        text="Reject (Esc)",
        command=on_reject,
        bg="#dc2626",
        fg="#ffffff",
        activebackground="#b91c1c",
        activeforeground="#ffffff",
        font=("Segoe UI", 10, "bold"),
        relief=tk.FLAT,
        padx=16,
        pady=6,
        cursor="hand2",
    ).pack(side=tk.RIGHT, padx=(8, 0))

    tk.Button(
        footer,
        text="Approve (Ctrl+Enter)",
        command=on_approve,
        bg="#16a34a",
        fg="#ffffff",
        activebackground="#15803d",
        activeforeground="#ffffff",
        font=("Segoe UI", 10, "bold"),
        relief=tk.FLAT,
        padx=16,
        pady=6,
        cursor="hand2",
    ).pack(side=tk.RIGHT)

    root.bind("<Escape>", on_reject)
    root.bind("<Control-Return>", on_approve)
    root.protocol("WM_DELETE_WINDOW", on_reject)

    popup_init_ms = (time.perf_counter() - t0) * 1000
    root.mainloop()
    return decision["approved"], decision["text"], popup_init_ms
