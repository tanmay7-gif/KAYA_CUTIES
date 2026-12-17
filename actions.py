import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from config import EXPORTS_DIR


@dataclass
class ActionOutcome:
    executed: bool
    summary: str
    output: str = ""
    saved_path: str = ""


def copy_to_clipboard(text: str) -> None:
    """Copy UTF-16LE text to Windows clipboard using clip.exe."""
    subprocess.run(
        ["clip.exe"],
        input=text.encode("utf-16-le"),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def execute_approved_action(
    task_type: str,
    approved_text: str,
    suggested_name: str = "export",
    run_terminal_cmd: bool = True,
) -> ActionOutcome:
    """Stage 6: Runs ONLY after explicit user approval."""
    if not approved_text.strip():
        return ActionOutcome(executed=False, summary="Approved payload was empty; nothing done.")

    if task_type == "terminal_error":
        copy_to_clipboard(approved_text)
        if not run_terminal_cmd:
            return ActionOutcome(
                executed=True,
                summary="Copied command to clipboard (dry-run mode).",
            )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", approved_text],
            capture_output=True,
            text=True,
            timeout=15,
        )
        combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        return ActionOutcome(
            executed=True,
            summary=f"Executed approved command (exit code {proc.returncode}) and copied to clipboard.",
            output=combined.strip(),
        )

    if task_type == "pdf_table":
        EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path: Path = EXPORTS_DIR / f"{suggested_name}_{stamp}.csv"
        out_path.write_text(approved_text + "\n", encoding="utf-8-sig")
        copy_to_clipboard(approved_text)
        return ActionOutcome(
            executed=True,
            summary=f"Saved CSV to {out_path.name} and copied table to clipboard.",
            saved_path=str(out_path),
        )

    # reply_draft or general_assist: copy safely to clipboard (user decides when to paste/send)
    copy_to_clipboard(approved_text)
    return ActionOutcome(
        executed=True,
        summary="Copied approved draft to clipboard (press Ctrl+V to paste).",
    )
