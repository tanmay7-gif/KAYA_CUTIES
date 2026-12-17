import re
import time
from dataclasses import dataclass
from ocr import OcrBox

TERMINAL_PROCESSES = {
    "windowsterminal.exe",
    "cmd.exe",
    "powershell.exe",
    "pwsh.exe",
    "wt.exe",
    "conhost.exe",
    "mintty.exe",
    "bash.exe",
    "code.exe",
    "pycharm64.exe",
    "idea64.exe",
}

PDF_PROCESSES = {
    "acrobat.exe",
    "acrord32.exe",
    "sumatrapdf.exe",
    "foxitpdfreader.exe",
    "foxitreader.exe",
}

CHAT_PROCESSES = {
    "teams.exe",
    "ms-teams.exe",
    "slack.exe",
    "discord.exe",
    "whatsapp.exe",
    "outlook.exe",
    "olk.exe",
    "thunderbird.exe",
    "telegram.exe",
}

ERROR_PATTERNS = [
    r"traceback \(most recent call last\)",
    r"\bmodulenotfounderror\b",
    r"\bimporterror\b",
    r"\bsyntaxerror\b",
    r"\btypeerror\b",
    r"\bvalueerror\b",
    r"\bfilenotfounderror\b",
    r"\bpermissionerror\b",
    r"\bcommandnotfoundexception\b",
    r"is not recognized as an internal or external command",
    r"is not recognized as the name of a cmdlet",
    r"command not found",
    r"no module named",
    r"\bfatal:",
    r"\berror:",
    r"npm err!",
    r"pip install",
    r"exit code [1-9]",
]

CHAT_TITLE_HINTS = (
    "gmail",
    "outlook",
    "mail",
    "inbox",
    "slack",
    "teams",
    "discord",
    "whatsapp",
    "linkedin",
    "messages",
    "reply",
    "form",
)


@dataclass
class ClassificationResult:
    task_type: str  # "terminal_error" | "pdf_table" | "reply_draft" | "general_assist"
    confidence: float
    reason: str
    classify_ms: float


def _count_tabular_rows(boxes: list[OcrBox]) -> int:
    """Count horizontal rows that contain 3+ horizontally separated cells."""
    if len(boxes) < 6:
        return 0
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
    return sum(1 for r in rows if len(r) >= 3)


def classify_screen(
    window_info: dict, ocr_text: str, ocr_boxes: list[OcrBox]
) -> ClassificationResult:
    """Stage 3: Deterministic rule-based task router (< 1 ms)."""
    t0 = time.perf_counter()

    proc = window_info.get("process", "").lower()
    title = window_info.get("title", "").lower()
    text_lower = ocr_text.lower()

    scores = {
        "terminal_error": 0.0,
        "pdf_table": 0.0,
        "reply_draft": 0.0,
    }
    reasons: dict[str, list[str]] = {k: [] for k in scores}

    # 1. Terminal / code error signals
    if proc in TERMINAL_PROCESSES:
        scores["terminal_error"] += 0.45
        reasons["terminal_error"].append(f"process={proc}")
    if any(k in title for k in ("powershell", "command prompt", "terminal", "cmd", "bash", "vscode")):
        scores["terminal_error"] += 0.25
        reasons["terminal_error"].append("terminal title")
    error_hits = sum(1 for pat in ERROR_PATTERNS if re.search(pat, text_lower))
    if error_hits:
        scores["terminal_error"] += min(0.65, 0.30 + 0.15 * error_hits)
        reasons["terminal_error"].append(f"{error_hits} error pattern(s)")

    # 2. PDF / Table signals
    if proc in PDF_PROCESSES:
        scores["pdf_table"] += 0.45
        reasons["pdf_table"].append(f"process={proc}")
    if ".pdf" in title or "pdf" in title:
        scores["pdf_table"] += 0.35
        reasons["pdf_table"].append("pdf in title")
    tabular_rows = _count_tabular_rows(ocr_boxes)
    if tabular_rows >= 3:
        scores["pdf_table"] += min(0.60, 0.25 + 0.07 * tabular_rows)
        reasons["pdf_table"].append(f"{tabular_rows} multi-column rows")

    # 3. Reply / Message / Form signals
    if proc in CHAT_PROCESSES:
        scores["reply_draft"] += 0.50
        reasons["reply_draft"].append(f"process={proc}")
    if any(h in title for h in CHAT_TITLE_HINTS):
        scores["reply_draft"] += 0.35
        reasons["reply_draft"].append("messaging/mail title")
    msg_cues = sum(
        1
        for cue in ("subject:", "from:", "to:", "reply", "type a message", "send", "regards", "hi ", "hello ")
        if cue in text_lower
    )
    if "?" in ocr_text:
        msg_cues += 1
    if msg_cues >= 2:
        scores["reply_draft"] += min(0.50, 0.20 + 0.10 * msg_cues)
        reasons["reply_draft"].append(f"{msg_cues} message cue(s)")

    best_task = max(scores, key=scores.get)
    best_score = scores[best_task]
    classify_ms = (time.perf_counter() - t0) * 1000

    if best_score < 0.35:
        return ClassificationResult(
            task_type="general_assist",
            confidence=best_score,
            reason="No strong specialized task signal",
            classify_ms=classify_ms,
        )

    return ClassificationResult(
        task_type=best_task,
        confidence=min(1.0, best_score),
        reason=", ".join(reasons[best_task]),
        classify_ms=classify_ms,
    )
